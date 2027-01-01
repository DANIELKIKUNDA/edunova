// University Lot 1 browser acceptance. All changes under test are driven by
// actual Flutter accessibility controls; API is used only to seed fictitious
// identities and a sibling institution for adversarial tenant testing, to confirm database state and
// to independently challenge authorization. No route interception/mocking,
// injected tokens, private documents or real payments.
const fs = require('node:fs');
const { test, expect } = require('@playwright/test');

const apiBase = process.env.EDUNOVA_API_URL || 'http://127.0.0.1:8000';
const appBase = process.env.EDUNOVA_ROBOT_APP_URL || 'http://127.0.0.1:8080';
const evidence = 'university-lot1-results';
const desktop = { width: 1440, height: 1000 };
const phone = { width: 360, height: 800 };
const journal = [];
fs.mkdirSync(evidence, { recursive: true });
function note(step, detail = {}) {
  journal.push({ at: new Date().toISOString(), step, ...detail });
}
async function shot(page, name) {
  await page.screenshot({ path: `${evidence}/${name}.png`, fullPage: true });
}
function shown(page, title, exact = false) {
  return page.getByText(title, { exact }).or(page.getByLabel(title, { exact })).first();
}
function action(page, title, exact = true) {
  return page.getByRole('button', { name: title, exact })
    .or(page.getByRole('tab', { name: title, exact }))
    .or(page.getByRole('link', { name: title, exact }))
    .first();
}
async function semantics(page) {
  await page.locator('flutter-view').waitFor({ state: 'attached', timeout: 120000 });
  const placeholder = page.locator('flt-semantics-placeholder');
  if (await placeholder.count()) await placeholder.evaluate(element => element.click());
}
async function goto(page, path, reload = false) {
  // Native-style GoRouter push can leave the old hash in the browser.
  // Reload when opening the same hash, rather than accidentally asserting
  // against the previous pushed page.
  const target = appBase + '/#' + path;
  const sameHash = page.url() === target;
  await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 120000 });
  if (reload || sameHash) await page.reload({ waitUntil: 'domcontentloaded', timeout: 120000 });
  await semantics(page);
}
async function scroll(page, dy) {
  const { width, height } = page.viewportSize();
  await page.mouse.move(width * .50, height * .60);
  await page.mouse.wheel(0, dy);
  await page.waitForTimeout(200); // allow Flutter to publish scrolled semantics
}
// Flutter may lazily create accessibility nodes as a real list is scrolled.
// Search visually via scroll rather than skipping UI or injecting DOM events.
async function reveal(page, locator, label) {
  if (await locator.isVisible()) return;
  for (const dy of [-560, -560, -560, -560, ...Array(16).fill(480)]) {
    await scroll(page, dy);
    if (await locator.isVisible()) return;
  }
  await expect(locator, `Visible control: ${label}`).toBeVisible({ timeout: 20000 });
}
async function tap(page, name, exact = true) {
  const target = action(page, name, exact).or(page.getByRole('menuitem', { name, exact })).or(page.getByLabel(name, { exact })).first();
  await reveal(page, target, name);
  await target.click();
}
async function see(page, text, exact = false) {
  await reveal(page, shown(page, text, exact), text);
}
async function type(page, label, value) {
  const field = page.getByLabel(label, { exact: true });
  const focused = page.locator('input:focus, textarea:focus');
  await reveal(page, field, label);
  for (let attempt = 1; attempt <= 3; attempt++) {
    await field.click();
    await focused.waitFor({ timeout: 10000 });
    await page.keyboard.press('ControlOrMeta+A');
    await page.keyboard.press('Backspace');
    await page.keyboard.type(value, { delay: 18 });
    if (await focused.inputValue() === value) return;
  }
  throw new Error(`Cannot type verified input "${label}"`);
}
async function pick(page, label, value) {
  const field = page.getByRole('combobox', { name: label, exact: false })
    .or(page.getByRole('button', { name: label, exact: false }))
    .or(page.getByLabel(label, { exact: false })).first();
  await reveal(page, field, label);
  await field.click();
  const option = page.getByRole('option', { name: value, exact: true })
    .or(page.getByRole('menuitem', { name: value, exact: true }))
    .or(page.getByRole('button', { name: value, exact: true }))
    .or(page.getByText(value, { exact: true }))
    .or(page.getByLabel(value, { exact: true })).last();
  await reveal(page, option, value);
  await option.click();
}
async function fill(page, fields) {
  for (const [label, value, dropdown] of fields) {
    if (dropdown) await pick(page, label, value);
    else await type(page, label, value);
  }
}
async function requiredResponse(page, method, path, label, status = 200) {
  const waiting = page.waitForResponse(r => new URL(r.url()).pathname === path &&
    r.request().method() === method, { timeout: 45000 });
  await tap(page, label);
  const response = await waiting;
  expect(response.status(), `${method} ${path}: ${await response.text()}`).toBe(status);
  return status === 204 ? null : response.json();
}
async function uiForm(page, label, fields, method, path, submit = 'Enregistrer') {
  await tap(page, label);
  await fill(page, fields);
  const result = await requiredResponse(page, method, path, submit);
  // Academic form owns its complete save/refresh cycle. Waiting for the
  // actual dialog to close avoids clicking the next page through its modal.
  await expect(action(page, submit)).toHaveCount(0, { timeout: 45000 });
  await expect(action(page, 'Annuler')).toHaveCount(0, { timeout: 45000 });
  await expect(page.getByRole('button', { name: /^Enregistrement/ })).toHaveCount(0, { timeout: 45000 });
  return result;
}
async function api(request, method, path, headers = {}, data, status = 200) {
  const res = await request.fetch(apiBase + path, { method, headers, ...(data === undefined ? {} : { data }) });
  expect(res.status(), `${method} ${path}: ${await res.text()}`).toBe(status);
  return res.json();
}
async function newAccount(request, suffix, role) {
  const email = `lot1-${role}-${suffix}@example.test`;
  const password = `Lot1-Robot-${suffix}!`;
  const registration = await api(request, 'POST', '/v1/identity/register', {}, {
    email, password, display_name: `Robot ${role}`, device_name: 'fixture-only',
  }, 201);
  return { role, email, password, id: registration.account_id, auth: { Authorization: 'Bearer ' + registration.access_token } };
}
async function login(page, account) {
  await goto(page, '/login');
  await expect(shown(page, 'Retrouve ton EduNova')).toBeVisible({ timeout: 120000 });
  await type(page, 'Téléphone ou e-mail', account.email);
  await type(page, 'Mot de passe', account.password);
  const session = await requiredResponse(page, 'POST', '/v1/identity/login', 'Se connecter');
  account.auth = { Authorization: 'Bearer ' + session.access_token };
  // Someone who already belongs to one institution lands in its workspace.
  await expect(page).toHaveURL(/#\/(onboarding|campus)/, { timeout: 60000 });
  if (!page.url().includes('/onboarding')) await goto(page, '/onboarding');
  if (account.role === 'student') {
    await fill(page, [
      ['Faculté / domaine', 'Sciences'], ['Filière / programme', 'Informatique'],
      ['Niveau', 'BAC1'], ['Semestre', 'S1'],
    ]);
    await tap(page, 'Continuer');
    await expect(page).toHaveURL(/#\/home/, { timeout: 60000 });
    note('login-ui', { role: account.role, personalProfile: true });
  } else {
    // A university professional or a new institution creator must never
    // fabricate a student's academic profile merely to access Campus.
    await see(page, 'Accéder à mon université');
    if (account.role === 'owner') await shot(page, '00-direct-campus-entry');
    await tap(page, 'Accéder à mon université');
    await expect(page).toHaveURL(/#\/campus/, { timeout: 60000 });
    await see(page, 'Mon université');
    // The preference may choose a start page, but every workspace still
    // revalidates membership with the server before exposing actions.
    await goto(page, '/bootstrap', true);
    await expect(page).toHaveURL(/#\/campus/, { timeout: 60000 });
    await goto(page, '/campus', true);
    await see(page, 'Mon université');
    if (account.role === 'owner') await shot(page, '00b-campus-after-restart');
    note('login-ui', { role: account.role, personalProfile: false, campusRestart: true });
  }
}
async function openCampus(page, institution, roleLabel, invited = false) {
  await goto(page, '/campus');
  await see(page, institution.name);
  if (invited) {
    await see(page, 'Invitation en attente', false);
    await requiredResponse(page, 'POST', `/v1/campus/institutions/${institution.id}/members/accept`,
      'Accepter l’invitation');
  }
  // A selected access card opens a real role workspace (not a fake tile).
  await tap(page, 'Ouvrir mon espace');
  await see(page, 'Aujourd’hui');
  await see(page, institution.name, false);
  await see(page, roleLabel, false);
}
async function noAction(page, label) {
  // Check the whole scrollable body including lazy Flutter semantics.
  for (let i = 0; i < 5; i++) await scroll(page, -520);
  for (let i = 0; i < 12; i++) {
    await expect(action(page, label), `Forbidden control ${label}`).toHaveCount(0, { timeout: 500 });
    await scroll(page, 450);
  }
  for (let i = 0; i < 6; i++) await scroll(page, -520);
}
async function newPage(browser, testInfo, name, viewport) {
  const context = await browser.newContext({
    baseURL: appBase, viewport, locale: 'fr-FR', timezoneId: 'Africa/Lubumbashi',
    ...(viewport.width <= 400 ? { isMobile: true, hasTouch: true } : {}),
  });
  await context.tracing.start({ screenshots: true, snapshots: true, sources: true });
  const page = await context.newPage();
  page.on('pageerror', error => note('browser-error', { role: name, message: String(error) }));
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.hostname === 'fonts.gstatic.com' ||
        (url.hostname === 'www.gstatic.com' && url.pathname.includes('flutter-canvaskit'))) {
      note('external-rendering-dependency', { role: name, host: url.hostname, path: url.pathname });
    }
  });
  page.on('response', response => {
    const path = new URL(response.url()).pathname;
    if (path.startsWith('/v1/')) note('http', { role: name,
      status: response.status(), method: response.request().method(), path });
  });
  return { page, context, name };
}
async function inviteUI(page, account, institution, roleFrench) {
  await tap(page, 'Inviter un membre');
  await type(page, 'Identifiant du compte', account.id);
  if (roleFrench !== 'Étudiant') await pick(page, 'Rôle', roleFrench);
  const result = await requiredResponse(page, 'POST', `/v1/campus/institutions/${institution.id}/members/invitations`, 'Inviter');
  expect(result.role).toBe(account.role);
  expect(result.state).toBe('invited');
  note('invitation-ui', { role: account.role });
  return result;
}

test.afterAll(() => fs.writeFileSync(`${evidence}/journal.json`, JSON.stringify(journal, null, 2)));

test('université fictive: espaces par rôle, structure réelle et connexion interrompue', async ({ browser, request }, testInfo) => {
  const suffix = `${Date.now()}-${Math.random().toString(16).slice(2, 6)}`;
  const labels = {
    owner: 'Responsable de l’établissement', rector: 'Recteur', admin: 'Administrateur',
    academic_admin: 'Secrétaire académique', faculty_admin: 'Doyen de faculté',
    teacher: 'Enseignant', student: 'Étudiant', auditor: 'Auditeur',
  };
  const accounts = {};
  const opened = [];
  async function userPage(role, viewport = desktop) {
    const browserSession = await newPage(browser, testInfo, role, viewport);
    opened.push(browserSession);
    await login(browserSession.page, accounts[role]);
    return browserSession;
  }
  try {
    // The real registration limiter allows eight accounts per source; never
    // disable it. Each has an isolated browser context and real login.
    for (const role of Object.keys(labels)) accounts[role] = await newAccount(request, suffix, role);
    const { page: owner, context: ownerContext } = await userPage('owner');
    const name = 'Université fictive Lot 1 ' + suffix;
    await goto(owner, '/campus');
    await tap(owner, 'Créer un établissement');
    await see(owner, 'Nouveau Campus');
    const institution = await uiForm(owner, 'Créer un établissement', [
      ['Nom officiel', name], ['Identifiant court (ex. institut-demo)', 'lot1-' + suffix], ['Ville', 'Lubumbashi'],
    ], 'POST', '/v1/campus/institutions');
    expect(institution.name).toBe(name);
    await see(owner, institution.name);
    const campus = `/v1/campus/institutions/${institution.id}`;
    const acad = `/v1/academic/institutions/${institution.id}/curricula`;
    await shot(owner, '01-created-university');
    await openCampus(owner, institution, labels.owner);
    await shot(owner, '02-owner-desktop-workspace');
    // Fixed wide-screen navigation has the same bounds as the central
    // workspace scrolls; it is not part of the scrollable action-card list.
    const overview = action(owner, 'Aujourd’hui').or(owner.getByLabel('Aujourd’hui', { exact: false })).first();
    await expect(overview).toBeVisible();
    const beforeNav = await overview.boundingBox();
    await scroll(owner, 540);
    const afterNav = await overview.boundingBox();
    expect(afterNav).toBeTruthy();
    expect(Math.abs(afterNav.y - beforeNav.y)).toBeLessThan(2);
    await scroll(owner, -540);
    await tap(owner, 'Organisation académique');
    await see(owner, 'Configuration Campus');
    await see(owner, '1. Structure académique');
    const editedInstitution = await uiForm(owner, 'Modifier l’établissement', [
      ['Nom officiel', name], ['Raison sociale', 'Institut fictif Lot 1'], ['Ville', 'Likasi'],
    ], 'PATCH', campus);
    expect(editedInstitution.id).toBe(institution.id);
    expect(editedInstitution.city).toBe('Likasi');
    expect(editedInstitution.legal_name).toBe('Institut fictif Lot 1');
    await see(owner, name);
    const campusUnit = await uiForm(owner, 'Campus', [['Nom', 'Campus Centre'], ['Code court', 'CTR']], 'POST', campus + '/units');
    await see(owner, campusUnit.name);
    const faculty = await uiForm(owner, 'Faculté', [
      ['Nom', 'Faculté sciences'], ['Code court', 'SCI'], ['Rattaché à', campusUnit.name, true],
    ], 'POST', campus + '/units');
    expect(faculty.parent_id).toBe(campusUnit.id);
    await see(owner, faculty.name);
    const foreignFaculty = await uiForm(owner, 'Faculté', [
      ['Nom', 'Faculté droit hors périmètre'], ['Code court', 'DRO'], ['Rattaché à', campusUnit.name, true],
    ], 'POST', campus + '/units');
    expect(foreignFaculty.parent_id).toBe(campusUnit.id);
    await see(owner, foreignFaculty.name);
    const dept = await uiForm(owner, 'Département', [
      ['Nom', 'Département informatique'], ['Code court', 'INF'], ['Rattaché à', faculty.name, true],
    ], 'POST', campus + '/units');
    expect(dept.parent_id).toBe(faculty.id);
    await see(owner, dept.name);
    const program = await uiForm(owner, 'Programme', [
      ['Nom', 'Licence informatique'], ['Code court', 'LINFO'], ['Rattaché à', dept.name, true],
    ], 'POST', campus + '/units');
    expect(program.parent_id).toBe(dept.id);
    await see(owner, program.name);
    await shot(owner, '03-hierarchy');

    const year = await uiForm(owner, 'Année académique', [
      ['Année (ex. 2026-2027)', '2026-2027'], ['Début (AAAA-MM-JJ)', '2026-09-01'], ['Fin (AAAA-MM-JJ)', '2027-07-31'],
    ], 'POST', campus + '/periods');
    await see(owner, year.name);
    const semester = await uiForm(owner, 'Semestre', [
      ['Période parente', year.name, true], ['Nom de la période', 'Semestre 1'],
      ['Début (AAAA-MM-JJ)', '2026-09-01'], ['Fin (AAAA-MM-JJ)', '2027-01-31'],
    ], 'POST', campus + '/periods');
    expect(semester.parent_id).toBe(year.id);
    const trimester = await uiForm(owner, 'Trimestre', [
      ['Période parente', semester.name, true], ['Nom de la période', 'Trimestre 1'],
      ['Début (AAAA-MM-JJ)', '2026-09-01'], ['Fin (AAAA-MM-JJ)', '2026-11-30'],
    ], 'POST', campus + '/periods');
    expect(trimester.parent_id).toBe(semester.id);
    const cohort = await uiForm(owner, 'Promotion', [
      ['Programme', program.name, true], ['Année académique', year.name, true],
      ['Nom de la promotion', 'BAC1 Informatique'], ['Niveau (ex. BAC1)', 'BAC1'],
    ], 'POST', campus + '/cohorts');
    expect(cohort.program_unit_id).toBe(program.id);
    expect(cohort.academic_period_id).toBe(year.id);
    await see(owner, cohort.name);
    await shot(owner, '04-year-and-cohort');

    const curriculum = await uiForm(owner, 'Programme de cours', [
      ['Programme', program.name, true], ['Année académique', year.name, true],
      ['Code du programme de cours', 'LINFO1'], ['Intitulé', 'Cours BAC1'], ['Numéro de version (ex. 1)', '1'],
    ], 'POST', acad);
    expect(curriculum.state).toBe('draft');
    await see(owner, 'Cours BAC1 · v1');
    await tap(owner, 'Valider et publier');
    await see(owner, 'Publication refusée', false);
    const invalid = await api(request, 'GET', acad + '/' + curriculum.id, accounts.owner.auth);
    expect(invalid.curriculum.state).toBe('draft');
    // Retry after a real refresh, then add a real course.
    await goto(owner, '/campus/setup/' + institution.id, true);
    await see(owner, name);
    const subject = await uiForm(owner, 'Ajouter une matière', [
      ['Intitulé de la matière', 'Algèbre fictive'], ['Code matière', 'ALG101'],
      ['Code unité d’enseignement', 'UE1'], ['Numéro du semestre', '1'],
      ['Crédits', '3'], ['Volume horaire', '30'], ['Niveau (ex. BAC1)', 'BAC1'],
    ], 'POST', acad + '/' + curriculum.id + '/courses');
    expect(subject.credits).toBe(3);
    const nextSubject = await uiForm(owner, 'Ajouter une matière', [
      ['Intitulé de la matière', 'Analyse fictive'], ['Code matière', 'ANA201'],
      ['Code unité d’enseignement', 'UE2'], ['Numéro du semestre', '2'],
      ['Crédits', '3'], ['Volume horaire', '30'], ['Niveau (ex. BAC1)', 'BAC1'],
    ], 'POST', acad + '/' + curriculum.id + '/courses');
    // Draft-only correction and removal: edit a real course, introduce a
    // temporary erroneous course, remove it, and verify the database.
    const temporary = await uiForm(owner, 'Ajouter une matière', [
      ['Intitulé de la matière', 'Cours temporaire'], ['Code matière', 'TMP101'],
      ['Code unité d’enseignement', 'UE3'], ['Numéro du semestre', '1'],
      ['Crédits', '1'], ['Volume horaire', '10'], ['Niveau (ex. BAC1)', 'BAC1'],
    ], 'POST', acad + '/' + curriculum.id + '/courses');
    await tap(owner, 'Voir matières');
    await tap(owner, 'Gérer la matière ' + subject.code);
    await tap(owner, 'Modifier la matière');
    await type(owner, 'Intitulé de la matière', 'Algèbre corrigée');
    const corrected = await requiredResponse(owner, 'PATCH',
      acad + '/' + curriculum.id + '/courses/' + subject.id, 'Enregistrer');
    expect(corrected.id).toBe(subject.id);
    expect(corrected.title).toBe('Algèbre corrigée');
    subject.title = corrected.title;
    await expect(action(owner, 'Enregistrer')).toHaveCount(0);
    await tap(owner, 'Voir matières');
    await see(owner, subject.title);
    await tap(owner, 'Gérer la matière ' + temporary.code);
    await tap(owner, 'Retirer du brouillon');
    await see(owner, 'Retirer cette matière du brouillon ?');
    const deleted = await requiredResponse(owner, 'DELETE', acad + '/' + curriculum.id + '/courses/' + temporary.id, 'Retirer');
    expect(deleted.removed).toBe(true);
    await tap(owner, 'Voir matières');
    await see(owner, subject.title);
    await expect(shown(owner, temporary.title)).toHaveCount(0);
    await tap(owner, 'Fermer');
    const prereq = await uiForm(owner, 'Ajouter un prérequis', [
      ['Matière à suivre', nextSubject.title, true],
      ['Matière préalable', subject.title, true],
      ['Statut minimum', 'Réussi', true],
    ], 'POST', acad + '/' + curriculum.id + '/prerequisites');
    expect(prereq.course_id).toBe(nextSubject.id);
    expect(prereq.required_course_id).toBe(subject.id);
    await tap(owner, 'Voir matières');
    await tap(owner, 'Retirer le prérequis');
    await see(owner, 'Retirer ce prérequis ?');
    const unlinked = await requiredResponse(owner, 'DELETE', acad + '/' + curriculum.id + '/prerequisites/' +
      nextSubject.id + '/' + subject.id, 'Retirer');
    expect(unlinked.removed).toBe(true);
    const noPrereqs = await api(request, 'GET', acad + '/' + curriculum.id, accounts.owner.auth);
    expect(noPrereqs.prerequisites).toHaveLength(0);
    expect(noPrereqs.courses.map(c => c.id)).not.toContain(temporary.id);
    const restored = await uiForm(owner, 'Ajouter un prérequis', [
      ['Matière à suivre', nextSubject.title, true], ['Matière préalable', subject.title, true],
      ['Statut minimum', 'Réussi', true],
    ], 'POST', acad + '/' + curriculum.id + '/prerequisites');
    expect(restored.required_course_id).toBe(subject.id);
    await tap(owner, 'Voir matières');
    await see(owner, subject.title);
    await see(owner, nextSubject.title);
    await tap(owner, 'Fermer');
    await tap(owner, 'Valider et publier');
    await see(owner, 'Publier le programme de cours ?');
    const published = await requiredResponse(owner, 'POST', acad + '/' + curriculum.id + '/publish', 'Publier');
    expect(published.state).toBe('published');
    await see(owner, 'Publié');
    const binding = await uiForm(owner, 'Associer une promotion', [
      ['Promotion compatible', cohort.name, true],
    ], 'POST', acad + '/' + curriculum.id + '/cohorts/' + cohort.id);
    expect(binding.cohort_id).toBe(cohort.id);
    await see(owner, 'Cours BAC1 · v1');
    await see(owner, 'Publié');
    await shot(owner, '05-curriculum-published');
    const cloned = await uiForm(owner, 'Nouvelle version', [
      ['Année académique', year.name, true], ['Intitulé', 'Cours BAC1 révision'],
    ], 'POST', acad + '/' + curriculum.id + '/clone');
    expect(cloned.id).not.toBe(curriculum.id);
    expect(cloned.version).toBe(curriculum.version + 1);
    expect(cloned.state).toBe('draft');
    const copied = await api(request, 'GET', acad + '/' + cloned.id, accounts.owner.auth);
    expect(copied.courses.map(c => c.code)).toEqual(expect.arrayContaining([subject.code, nextSubject.code]));
    expect(copied.courses.map(c => c.id)).not.toContain(subject.id);
    expect(copied.prerequisites).toHaveLength(1);
    const copiedIds = copied.courses.map(c => c.id);
    expect(copiedIds).toContain(copied.prerequisites[0].required_course_id);
    await see(owner, 'Cours BAC1 révision · v2');
    await shot(owner, '05b-cloned-draft-with-new-identifiers');

    // Rename official labels through the actual form, retaining identifiers
    // and parent relationships. Reload from a fresh Flutter page after each.
    await goto(owner, '/campus/setup/' + institution.id, true);
    await see(owner, faculty.name);
    const facultyChanged = await uiForm(owner, 'Modifier le nom : ' + faculty.name,
      [['Nom', 'Faculté sciences exactes']], 'PATCH', campus + '/units/' + faculty.id);
    expect(facultyChanged.id).toBe(faculty.id);
    expect(facultyChanged.parent_id).toBe(campusUnit.id);
    expect(facultyChanged.row_version).toBe(faculty.row_version + 1);
    await see(owner, facultyChanged.name);
    const yearChanged = await uiForm(owner, 'Modifier le nom : ' + year.name,
      [['Nom', 'Année officielle 2026-2027']], 'PATCH', campus + '/periods/' + year.id);
    expect(yearChanged.id).toBe(year.id);
    await see(owner, yearChanged.name);
    const cohortChanged = await uiForm(owner, 'Modifier le nom : ' + cohort.name,
      [['Nom', 'Promotion Informatique BAC1']], 'PATCH', campus + '/cohorts/' + cohort.id);
    expect(cohortChanged.id).toBe(cohort.id);
    await see(owner, cohortChanged.name);
    await goto(owner, '/campus/setup/' + institution.id, true);
    await see(owner, facultyChanged.name);
    await see(owner, yearChanged.name);
    await see(owner, cohortChanged.name);
    const units = await api(request, 'GET', campus + '/units', accounts.owner.auth);
    expect(units.find(u => u.id === faculty.id).name).toBe(facultyChanged.name);
    expect(units.find(u => u.id === program.id).parent_id).toBe(dept.id);
    const periods = await api(request, 'GET', campus + '/periods', accounts.owner.auth);
    expect(periods.find(p => p.id === year.id).name).toBe(yearChanged.name);
    expect(periods.find(p => p.id === semester.id).parent_id).toBe(year.id);
    const cohorts = await api(request, 'GET', campus + '/cohorts', accounts.owner.auth);
    expect(cohorts.find(c => c.id === cohort.id).name).toBe(cohortChanged.name);
    const details = await api(request, 'GET', acad + '/' + curriculum.id, accounts.owner.auth);
    expect(details.curriculum.state).toBe('published');
    expect(details.courses.map(c => c.id)).toContain(subject.id);
    expect(details.prerequisites).toHaveLength(1);
    expect(periods.find(p => p.id === trimester.id).parent_id).toBe(semester.id);
    const profile = await api(request, 'GET', campus, accounts.owner.auth);
    expect(profile.city).toBe('Likasi');
    await tap(owner, 'Archiver');
    await see(owner, 'Archiver cette version publiée ?');
    const archived = await requiredResponse(owner, 'POST', acad + '/' + curriculum.id + '/retire', 'Archiver');
    expect(archived.state).toBe('retired');
    const historical = await api(request, 'GET', acad + '/' + curriculum.id, accounts.owner.auth);
    expect(historical.curriculum.state).toBe('retired');
    expect(historical.courses.map(c => c.id)).toContain(subject.id);
    await see(owner, 'Archivé');
    await shot(owner, '06-reloaded-persisted-organization');
    note('organization-persisted', { units: units.length, periods: periods.length,
      cohorts: cohorts.length, published: true, archived: true, cloned: true, prerequisites: 1, renamed: 3 });

    // Invite teacher and student with the quick workspace dialog, then
    // all other roles through the institution's membership directory.
    await openCampus(owner, institution, labels.owner);
    await inviteUI(owner, accounts.teacher, institution, 'Enseignant');
    await inviteUI(owner, accounts.student, institution, 'Étudiant');
    await tap(owner, 'Organisation académique');
    await see(owner, '5. Membres et accès');
    for (const role of ['rector', 'admin', 'academic_admin', 'faculty_admin', 'auditor']) {
      const fields = [['Identifiant du compte EduNova', accounts[role].id], ['Rôle', labels[role], true]];
      if (role === 'faculty_admin') fields.push(['Périmètre académique', facultyChanged.name, true]);
      const member = await uiForm(owner, 'Inviter un membre', fields, 'POST', campus + '/members/invitations');
      expect(member.role).toBe(role);
      expect(member.state).toBe('invited');
      if (role === 'faculty_admin') expect(member.unit_id).toBe(faculty.id);
      note('invitation-ui', { role });
      await see(owner, accounts[role].id, false);
    }
    await goto(owner, '/campus/workspace/' + institution.id);
    await see(owner, name, false);

    // No institutional writes while disconnected. Fail closed rather than
    // retain an old permissions grant; after reconnect reopen the workspace.
    await ownerContext.setOffline(true);
    await tap(owner, 'Actualiser mes droits');
    await see(owner, 'Connexion nécessaire', false);
    await expect(action(owner, 'Organisation académique')).toHaveCount(0);
    await shot(owner, '07-owner-offline-denies-institutional-actions');
    await ownerContext.setOffline(false);
    await tap(owner, 'Réessayer');
    await see(owner, name, false);
    await see(owner, labels.owner, false);
    await see(owner, 'Organisation académique');
    await shot(owner, '08-owner-reconnected');
    await ownerContext.setOffline(true);
    await tap(owner, 'Actualiser mes droits');
    await see(owner, 'Connexion nécessaire');
    await tap(owner, 'Mes téléchargements');
    await see(owner, 'Contenus hors connexion');
    await see(owner, 'Aucun contenu téléchargé');
    await shot(owner, '08b-personal-downloads-still-open-offline');
    await tap(owner, /^(Retour|Back)$/);
    await see(owner, 'Connexion nécessaire');
    await ownerContext.setOffline(false);
    await tap(owner, 'Réessayer');
    await see(owner, name, false);
    note('connection-lost-and-recovered', { policy: 'fail-closed, no institutional offline writes' });

    // A separate account owns another fictitious university. This genuine
    // tenant (not an invalid ID) must be inaccessible from the first owner.
    const other = await api(request, 'POST', '/v1/campus/institutions', accounts.teacher.auth, {
      name: 'Campus privé hors compte ' + suffix, slug: 'other-' + suffix, country_code: 'CD',
    });
    await api(request, 'GET', `/v1/campus/institutions/${other.id}/units`, accounts.owner.auth, undefined, 403);
    await goto(owner, '/campus/workspace/' + other.id, true);
    await see(owner, 'Accès institutionnel non autorisé', false);
    await expect(shown(owner, other.name)).toHaveCount(0);
    await expect(action(owner, 'Organisation académique')).toHaveCount(0);
    await shot(owner, '09-owner-wrong-tenant-denied');

    // All eight roles use real UI interactions. A teacher account has two
    // universities; select its primary university by institution name/deep
    // link rather than trusting the first access card.
    for (const role of ['rector', 'admin', 'academic_admin', 'faculty_admin', 'teacher', 'student', 'auditor']) {
      const { page, context } = await userPage(role, role === 'student' || role === 'teacher' ? phone : desktop);
      if (role === 'teacher') {
        await goto(page, '/campus');
        await see(page, institution.name);
        await requiredResponse(page, 'POST', campus + '/members/accept', 'Accepter l’invitation');
        await goto(page, '/campus/workspace/' + institution.id);
        await see(page, 'Aujourd’hui');
        await see(page, labels[role], false);
        await see(page, name, false);
      } else {
        await openCampus(page, institution, labels[role], true);
      }
      await shot(page, `10-${role}-workspace`);
      if (['rector', 'admin', 'academic_admin', 'faculty_admin'].includes(role)) {
        await see(page, 'Organisation académique');
        await tap(page, 'Organisation académique');
        await see(page, 'Configuration Campus');
        await see(page, facultyChanged.name);
        if (role === 'faculty_admin') {
          await expect(shown(page, foreignFaculty.name)).toHaveCount(0);
          // Real API cannot return sibling organizational data or authorize its write.
          const scoped = await api(request, 'GET', campus + '/units', accounts[role].auth);
          expect(scoped.map(u => u.id)).not.toContain(foreignFaculty.id);
          expect(scoped.map(u => u.id)).toContain(program.id);
          await api(request, 'POST', campus + '/units', accounts[role].auth, {
            kind: 'department', name: 'Hors périmètre', code: 'DENIED', parent_id: foreignFaculty.id,
          }, 403);
          const extension = await uiForm(page, 'Département', [
            ['Nom', 'Département géré par faculté'], ['Code court', 'FAC-OK'],
            ['Rattaché à', facultyChanged.name, true],
          ], 'POST', campus + '/units');
          expect(extension.parent_id).toBe(faculty.id);
          await see(page, extension.name);
          await shot(page, '11-faculty-scoped-write');
        }
      } else {
        await noAction(page, 'Organisation académique');
        await noAction(page, 'Inviter un membre');
        await api(request, 'POST', campus + '/units', accounts[role].auth, {
          kind: 'faculty', name: 'Non autorisée', code: 'DENIED-' + role,
        }, 403);
        await goto(page, '/campus/setup/' + institution.id);
        await see(page, 'Accès refusé ou session modifiée', false);
        await expect(action(page, 'Faculté')).toHaveCount(0);
        await goto(page, '/campus/workspace/' + institution.id);
        await see(page, 'Aujourd’hui');
        if (role === 'teacher' || role === 'student') {
          await see(page, 'Cours et TP');
          await tap(page, 'Cours et TP');
          await see(page, 'Cours et TP');
          await see(page, role === 'teacher' ? 'Aucun cours ne vous est encore attribué dans cette université.'
            : 'Aucun cours publié pour votre promotion pour l’instant.');
        } else {
          await see(page, 'Membres et accès');
          const directoryRead = page.waitForResponse(r => new URL(r.url()).pathname === campus + '/members' &&
            r.request().method() === 'GET', { timeout: 45000 });
          await tap(page, 'Membres et accès');
          const directoryResponse = await directoryRead;
          expect(directoryResponse.status()).toBe(200);
          const directory = await directoryResponse.json();
          expect(directory.map(m => m.account_id)).toContain(accounts.owner.id);
          await see(page, 'Membres et accès');
          await see(page, 'Lecture seule', false);
          await see(page, accounts.owner.id, false);
          await expect(action(page, 'Inviter un membre')).toHaveCount(0);
          await expect(action(page, 'Gérer le membre ' + accounts.owner.id)).toHaveCount(0);
          await shot(page, '12b-auditor-read-only-directory');
          await goto(page, '/campus/workspace/' + institution.id);
          await see(page, labels.auditor, false);
          await see(page, 'Tableau de bord académique');
          await tap(page, 'Tableau de bord académique');
          await see(page, 'Intelligence Campus');
          await see(page, 'Intelligence institutionnelle', false);
        }
        await shot(page, `12-${role}-real-destination`);
      }
      note('role-verified', { role, viewport: page.viewportSize() });
      if (role === 'auditor') {
        // This tab retains the old auditor JWT while the owner changes its
        // actual membership; refreshing cannot keep the stale access grant.
        await goto(page, '/campus/workspace/' + institution.id);
        await see(page, labels.auditor, false);
        await goto(owner, '/campus/setup/' + institution.id, true);
        await see(owner, '5. Membres et accès');
        await tap(owner, 'Gérer le membre ' + accounts.auditor.id);
        await tap(owner, 'Suspendre');
        await see(owner, 'Suspendre cet accès ?');
        const suspended = await requiredResponse(owner, 'PATCH',
          campus + '/members/' + accounts.auditor.id + '/state', 'Suspendre');
        expect(suspended.state).toBe('suspended');
        await tap(page, 'Actualiser mes droits');
        await see(page, 'Accès institutionnel non autorisé', false);
        await api(request, 'GET', campus + '/units', accounts.auditor.auth, undefined, 403);
        await shot(page, '13-suspended-stale-session-denied');

        await tap(owner, 'Gérer le membre ' + accounts.auditor.id);
        await tap(owner, 'Réactiver');
        await see(owner, 'Réactiver cet accès ?');
        const reactivated = await requiredResponse(owner, 'PATCH',
          campus + '/members/' + accounts.auditor.id + '/state', 'Réactiver');
        expect(reactivated.state).toBe('active');
        await tap(page, 'Réessayer');
        await see(page, labels.auditor, false);
        await tap(owner, 'Gérer le membre ' + accounts.auditor.id);
        await tap(owner, 'Modifier le rôle');
        await pick(owner, 'Rôle', labels.teacher);
        const changed = await requiredResponse(owner, 'PATCH',
          campus + '/members/' + accounts.auditor.id + '/role', 'Enregistrer');
        expect(changed.role).toBe('teacher');
        await tap(page, 'Actualiser mes droits');
        await see(page, labels.teacher, false);
        await see(page, 'Cours et TP');
        await expect(action(page, 'Tableau de bord académique')).toHaveCount(0);
        await shot(page, '14-role-changed-and-live-rights-rechecked');

        // Explicit browser logout across all devices is an existing supported
        // UI operation. The account switch must not restore the preceding role.
        await goto(page, '/security');
        await see(page, 'Appareils connectés');
        await tap(page, 'Déconnecter tous les appareils');
        await expect(page).toHaveURL(/#\/login/, { timeout: 60000 });
        await goto(page, '/campus/workspace/' + institution.id);
        await expect(page).toHaveURL(/#\/login/, { timeout: 60000 });
        await shot(page, '15-logout-denies-protected-workspace');
        // Different account cannot silently claim this device's existing
        // personal database. A successful HTTP login is deliberately refused
        // by the local ownership guard and the institutional page stays denied.
        await type(page, 'Téléphone ou e-mail', accounts.owner.email);
        await type(page, 'Mot de passe', accounts.owner.password);
        await requiredResponse(page, 'POST', '/v1/identity/login', 'Se connecter');
        await see(page, 'Connexion impossible.', false);
        await expect(page).toHaveURL(/#\/login/);
        await expect(shown(page, name)).toHaveCount(0);
        await shot(page, '16-account-switch-local-ownership-refused');

        await tap(owner, 'Gérer le membre ' + accounts.auditor.id);
        await tap(owner, 'Révoquer');
        await see(owner, 'Révoquer cet accès ?');
        const revoked = await requiredResponse(owner, 'PATCH',
          campus + '/members/' + accounts.auditor.id + '/state', 'Révoquer');
        expect(revoked.state).toBe('revoked');
        const members = await api(request, 'GET', campus + '/members', accounts.owner.auth);
        expect(members.find(m => m.account_id === accounts.auditor.id).state).toBe('revoked');
        note('membership-suspend-reactivate-role-change-logout', { oldJwtDenied: true, revoked: true });
      }
      // Close role browser after its journey. Contexts never share account storage.
      await context.tracing.stop({ path: `${evidence}/trace-${role}.zip` });
      await context.close();
      opened.splice(opened.findIndex(item => item.context === context), 1);
    }
    expect(journal.filter(n => n.step === 'role-verified')).toHaveLength(7);
    const errors = journal.filter(n => n.step === 'browser-error');
    expect(errors, JSON.stringify(errors)).toHaveLength(0);
    const remoteRendering = journal.filter(n => n.step === 'external-rendering-dependency');
    expect(remoteRendering, 'The normal French screens must use bundled fonts and engine').toHaveLength(0);
    note('lot1-journey-complete', { roles: 8, database: 'verified via real HTTP', physicalAndroid: false });
  } catch (error) {
    for (const { page, name } of opened) {
      await shot(page, `failure-${name}`).catch(() => {});
      console.log(`--- ${name} URL: ${page.url()}`);
      console.log(await page.locator('body').ariaSnapshot({ timeout: 5000 }).catch(() => '(semantics unavailable)'));
    }
    throw error;
  } finally {
    for (const { context, name } of opened) {
      await context.tracing.stop({ path: `${evidence}/trace-${name}.zip` }).catch(() => {});
      await context.close().catch(() => {});
    }
  }
});
