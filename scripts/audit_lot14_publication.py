from use_case_sources import UseCases
from pathlib import Path
r=Path(__file__).resolve().parents[1]
checks={
'publication module':(UseCases(r,'publication')).exists(),
'migration 0012':(r/'services/api/migrations/0012_academic_publication_v0_15_0.sql').exists(),
'router mounted':'publication_router' in (r/'services/api/app/main.py').read_text(),
'preflight':'publication_preflight_failed' in (UseCases(r,'publication')).read_text(),
'published exact revision':'published_revision_matches' in (UseCases(r,'publication')).read_text(),
'rights gate':'rights_clear' in (UseCases(r,'publication')).read_text(),
'scheduled':'SCHEDULED' in (UseCases(r,'publication')).read_text(),
'rollout':'rollout_percentage' in (UseCases(r,'publication')).read_text(),
'premium':'premium_required' in (UseCases(r,'publication')).read_text(),
'offline':'offline_allowed' in (UseCases(r,'publication')).read_text(),
'snapshot sha':'sha256' in (UseCases(r,'publication')).read_text(),
'withdraw':'withdraw' in (UseCases(r,'publication')).read_text(),
'audit':'publication.release.published' in (UseCases(r,'publication')).read_text(),
'UI center':(r/'apps/admin/lib/src/features/editorial/publication_center_page.dart').exists(),
'UI filters':'ChoiceChip' in (r/'apps/admin/lib/src/features/editorial/publication_center_page.dart').read_text(),
'branding':'From Volcano Tech' in (r/'apps/admin/lib/src/features/editorial/publication_center_page.dart').read_text(),
'ADR':(r/'docs/architecture/ADR-015-academic-publishing-distribution.md').exists(),
'acceptance':(r/'docs/certification/LOT14_ACCEPTANCE_v0.15.0.md').exists(),
}
for k,v in checks.items(): print(('PASS' if v else 'FAIL'),k)
print(f"{sum(checks.values())}/{len(checks)} PASS")
raise SystemExit(0 if all(checks.values()) else 1)
