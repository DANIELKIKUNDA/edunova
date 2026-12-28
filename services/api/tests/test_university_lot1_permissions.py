"""Independent real-auth oracle for the university administration foundation.

Never derives expected permissions from the production enum/policy or the UI.
A deliberately synthetic institution is tested with real JWTs, persisted
memberships and actual HTTP commands, not mocked auth/dependencies.
"""
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_university_lot1_roles_scope_and_revocation():
    suffix = uuid4().hex
    client = TestClient(app, client=(f"lot1-http-{suffix}.example.test", 50000))

    def call(method, path, token=None, expected=200, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        result = client.request(method, "/v1" + path, headers=headers, **kwargs)
        assert result.status_code == expected, (
            method, path, result.status_code, result.text
        )
        return result.json()

    def account(role):
        # Independent synthetic clients preserve the real registration throttle.
        registrar = TestClient(
            app, client=(f"lot1-{role}-{suffix}.example.test", 50000)
        )
        result = registrar.post("/v1/identity/register", json={
            "display_name": f"Test {role}", "email": f"{role}-{suffix}@example.test",
            "password": "Lot1-Fictitious!2027", "device_name": "Lot1 robot",
        })
        assert result.status_code == 201, result.text
        data = result.json()
        return data["account_id"], data["access_token"]

    # Explicit independent oracle; do not replace this with the production permission set.
    roles = ("owner", "rector", "admin", "academic_admin", "faculty_admin",
             "teacher", "student", "auditor", "outsider", "invited")
    accounts = {role: account(role) for role in roles}
    owner = accounts["owner"][1]
    outsider = accounts["outsider"][1]
    inst = call("POST", "/campus/institutions", owner, json={
        "name": "Université de recette strictement fictive",
        "slug": f"lot1-{suffix}", "country_code": "CD",
    })
    tenant = "/campus/institutions/" + inst["id"]
    other_inst = call("POST", "/campus/institutions", outsider, json={
        "name": "Autre campus fictif",
        "slug": f"lot1-other-{suffix}", "country_code": "CD",
    })
    other = "/campus/institutions/" + other_inst["id"]
    own_faculty = call("POST", tenant + "/units", owner, json={
        "kind": "faculty", "name": "Sciences", "code": "SCI",
    })
    other_faculty = call("POST", tenant + "/units", owner, json={
        "kind": "faculty", "name": "Lettres", "code": "LET",
    })
    program = call("POST", tenant + "/units", owner, json={
        "kind": "program", "name": "Informatique", "code": "INF",
        "parent_id": own_faculty["id"],
    })
    year = call("POST", tenant + "/periods", owner, json={
        "kind": "academic_year", "name": "2026-2027",
        "starts_on": "2026-09-01", "ends_on": "2027-07-31",
    })
    for role in roles[1:]:
        if role == "outsider":
            continue
        account_id, token = accounts[role]
        scope_id = (own_faculty["id"] if role in {"faculty_admin", "teacher"}
                    else other_faculty["id"] if role == "student" else None)
        membership = call("POST", tenant + "/members/invitations", owner, json={
            "account_id": account_id, "role": "student" if role == "invited" else role,
            "unit_id": scope_id,
        })
        assert membership["state"] == "invited"
        if role != "invited":
            assert call("POST", tenant + "/members/accept", token)["state"] == "active"

    structure_writers = {"owner", "rector", "admin", "academic_admin", "faculty_admin"}
    period_writers = {"owner", "rector", "admin", "academic_admin"}
    permission_denied = {"outsider", "invited"}
    for role, (account_id, token) in accounts.items():
        read_status = 403 if role in permission_denied else 200
        for path in (tenant, tenant + "/units", tenant + "/periods", tenant + "/cohorts",
                     tenant + "/members"):
            call("GET", path, token, expected=read_status)
        # A valid JWT is not a global tenant pass.
        if role != "outsider":
            for path in (other, other + "/units", other + "/members"):
                call("GET", path, token, expected=403)
        if role in permission_denied:
            call("POST", tenant + "/units", token, expected=403, json={
                "kind": "department", "name": "Accès interdit", "code": f"NO-{role}",
                "parent_id": own_faculty["id"],
            })
            continue
        if role == "faculty_admin":
            scoped = call("GET", tenant + "/units", token)
            assert own_faculty["id"] in {u["id"] for u in scoped}
            assert other_faculty["id"] not in {u["id"] for u in scoped}
        directory = call("GET", tenant + "/members", token)
        directory_ids = {member["account_id"] for member in directory}
        if role in {"student", "teacher"}:
            assert directory_ids == {account_id}
        elif role == "faculty_admin":
            assert accounts["student"][0] not in directory_ids
            assert accounts["teacher"][0] in directory_ids
        elif role == "auditor":
            assert accounts["student"][0] in directory_ids
        for target, scope in (("own", own_faculty), ("other", other_faculty)):
            allowed = role in structure_writers and not (
                role == "faculty_admin" and target == "other"
            )
            call("POST", tenant + "/units", token, expected=200 if allowed else 403, json={
                "kind": "department", "name": f"Département {role} {target}",
                "code": f"{role}-{target}", "parent_id": scope["id"],
            })
        call("POST", tenant + "/periods", token,
             expected=200 if role in period_writers else 403, json={
                 "kind": "term", "name": f"Période {role}",
                 "starts_on": "2026-10-01", "ends_on": "2026-11-30",
                 "parent_id": year["id"],
             })
        call("POST", f"/academic/institutions/{inst['id']}/curricula", token,
             expected=200 if role in period_writers else 403, json={
                 "program_unit_id": program["id"],
                 "effective_academic_year_id": year["id"],
                 "code": f"CUR-{role}", "title": f"Cursus {role}",
                 "version": list(roles).index(role) + 1,
             })

    # An already-issued JWT cannot keep a revoked university permission alive.
    teacher_id, teacher = accounts["teacher"]
    member = next(m for m in call("GET", tenant + "/members", owner)
                  if m["account_id"] == teacher_id)
    call("PATCH", tenant + f"/members/{teacher_id}/state", owner, json={
        "state": "suspended", "expected_version": member["row_version"],
    })
    call("GET", tenant + "/units", teacher, expected=403)
    call("POST", tenant + "/units", teacher, expected=403, json={
        "kind": "department", "name": "Accès révoqué", "code": "REVOKED",
        "parent_id": own_faculty["id"],
    })
    # Inspect the persisted read model as owner, not the success of the command alone.
    codes = {unit["code"] for unit in call("GET", tenant + "/units", owner)}
    for role in structure_writers:
        assert f"{role}-own".upper() in codes
    for role in {"teacher", "student", "auditor", "faculty_admin"}:
        assert f"{role}-other".upper() not in codes
    assert "REVOKED" not in codes


def test_mobile_workspace_domain_and_query_are_independent_of_flutter_and_io():
    """Verify the new role projection's module boundary, not business correctness."""
    from pathlib import Path
    import re

    root = Path(__file__).resolve().parents[3]
    campus = root / "apps/mobile/lib/src/features/campus"
    core_paths = list((campus / "domain").glob("*.dart")) + list(
        (campus / "application").glob("*.dart")
    )
    assert core_paths, "The Campus workspace domain/application model is missing"
    violations = []
    for path in core_paths:
        for dependency in re.findall(
            r"(?m)^\s*(?:import|export)\s+['\"]([^'\"]+)['\"]",
            path.read_text(encoding="utf-8"),
        ):
            if dependency.startswith(("dart:io", "dart:html", "package:flutter",
                                      "package:dio", "package:drift",
                                      "package:http")) or any(
                f"/{layer}/" in dependency for layer in ("presentation", "infrastructure", "core")
            ):
                violations.append(f"{path.name}: {dependency}")
            if path.parent.name == "domain" and "/application/" in dependency:
                violations.append(f"{path.name}: {dependency}")
    assert not violations, violations
