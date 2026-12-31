// EduNova student robot.
//
// This test drives the real Flutter Web build like a student would: it opens
// the app on a fresh browser, creates an account from the sign-in screen, fills
// the academic onboarding, visits every main tab, pays Premium with sandbox
// Mobile Money and comes back later to find its session intact. Every request
// goes through the real API and its PostgreSQL database; only the operator's
// confirmation is simulated, by posting the signed sandbox webhook that a
// Mobile Money provider would send once the student approves on the phone.
const fs = require('node:fs');
const { test, expect } = require('@playwright/test');

const apiBase = process.env.EDUNOVA_API_URL || 'http://127.0.0.1:8000';
const evidenceDir = 'robot-results';

fs.mkdirSync(evidenceDir, { recursive: true });

const journal = [];
function note(step, detail = {}) {
  journal.push({ at: new Date().toISOString(), step, ...detail });
}

async function snap(page, name) {
  await page.screenshot({ path: `${evidenceDir}/${name}.png`, fullPage: true });
}

async function enableSemantics(page) {
  await page.locator('flutter-view').waitFor({ state: 'attached', timeout: 120000 });
  // Flutter draws on a canvas until accessibility semantics are on. Turning
  // them on exposes the same labelled controls a screen reader would use.
  const placeholder = page.locator('flt-semantics-placeholder');
  if (await placeholder.count()) {
    await placeholder.evaluate((element) => element.click());
  }
}

function control(page, name) {
  const exact = typeof name === 'string';
  return page
    .getByRole('button', { name, exact })
    .or(page.getByRole('tab', { name, exact }))
    .or(page.getByRole('link', { name, exact }))
    .first();
}

async function tap(page, name) {
  const target = control(page, name);
  await expect(target).toBeVisible();
  await target.click();
}

async function type(page, label, value, { exact = true } = {}) {
  // Keyboard input follows the same path as a real person and reliably reaches
  // Flutter's text controllers, including obscured password fields. Like a
  // careful person, the robot checks what it typed and corrects it: a key
  // pressed before Flutter has focused the field is otherwise lost.
  const field = page.getByLabel(label, { exact });
  const focused = page.locator('input:focus, textarea:focus');
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await field.click();
    const hasInput = await focused.waitFor({ timeout: 5000 }).then(() => true, () => false);
    if (hasInput) {
      await page.keyboard.press('ControlOrMeta+A');
      await page.keyboard.press('Backspace');
    }
    await page.keyboard.type(value, { delay: 25 });
    if (!hasInput) return;
    const typed = await focused.inputValue().catch(() => value);
    if (typed === value) return;
    note('retyped', { label, attempt });
  }
  throw new Error(`Could not type into "${label}"`);
}

function shown(page, text) {
  // Flutter Web exposes plain text as text nodes, but buttons, segments and
  // chips as accessible names: look for both, as a screen reader would.
  return page.getByText(text).or(page.getByLabel(text)).first();
}

async function openTab(page, label, landmark) {
  // Navigation destinations announce "<label>" followed by their position.
  await tap(page, new RegExp(`^${label}`));
  await expect(shown(page, landmark)).toBeVisible();
  note(`tab:${label}`);
}

// What the robot saw, printed when a journey fails, so a red run explains
// itself without downloading anything.
const traffic = [];
test.beforeEach(({ page }) => {
  traffic.length = 0;
  page.on('response', (response) => {
    const url = new URL(response.url());
    if (url.pathname.startsWith('/v1/')) traffic.push(`${response.status()} ${response.request().method()} ${url.pathname}`);
  });
  page.on('console', (message) => {
    if (message.type() === 'error' || message.type() === 'warning') traffic.push(`console.${message.type()}: ${message.text()}`);
  });
});

test.afterEach(async ({ page }, testInfo) => {
  if (testInfo.status === testInfo.expectedStatus) return;
  console.log(`\n--- Robot diagnostics: ${testInfo.title}`);
  console.log(`URL: ${page.url()}`);
  console.log(`API and console:\n${traffic.slice(-40).join('\n') || '(none)'}`);
  try {
    console.log(`Screen (accessibility tree):\n${await page.locator('body').ariaSnapshot({ timeout: 5000 })}`);
  } catch (error) {
    console.log(`Screen unavailable: ${error}`);
  }
});

test.afterAll(() => {
  fs.writeFileSync(`${evidenceDir}/journal.json`, JSON.stringify(journal, null, 2));
});

test('a new student signs up, studies and pays Premium like a real person', async ({ page, request }) => {
  const suffix = `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
  const email = `robot-${suffix}@example.test`;
  const password = `Robot-${suffix}!`;
  const momoNumber = '+243990000123';

  page.on('pageerror', (error) => note('browser-error', { message: String(error) }));

  // 1. First launch on a clean browser: the app must offer sign-in, not an error.
  await page.goto('/', { waitUntil: 'domcontentloaded', timeout: 120000 });
  await enableSemantics(page);
  await expect(page).toHaveURL(/#\/login/, { timeout: 120000 });
  await expect(shown(page, 'Retrouve ton EduNova')).toBeVisible({ timeout: 120000 });
  await expect(page.getByText('Impossible d’ouvrir les données locales.')).toHaveCount(0);
  await snap(page, '01-first-launch-sign-in');
  note('first-launch', { url: page.url() });

  // 2. Create an account from the sign-in screen.
  await tap(page, 'Créer un compte EduNova');
  await expect(shown(page, 'Un seul compte, tous tes appareils')).toBeVisible();
  await type(page, 'Nom ou pseudonyme', 'Robot Étudiant');
  await type(page, 'Téléphone ou e-mail', email);
  await type(page, 'Mot de passe · 8 caractères minimum', password);
  const registration = page.waitForResponse(
    (response) => response.url().endsWith('/v1/identity/register') && response.request().method() === 'POST',
  );
  await tap(page, 'Créer mon compte');
  const registered = await registration;
  expect(registered.status()).toBe(201);
  const session = await registered.json();
  const auth = { Authorization: `Bearer ${session.access_token}` };
  note('registered', { status: registered.status() });

  // 3. Onboarding: describe the academic path.
  await expect(page).toHaveURL(/#\/onboarding/, { timeout: 60000 });
  await expect(shown(page, 'Configure ton parcours')).toBeVisible();
  await snap(page, '02-onboarding');
  await type(page, 'Faculté / domaine', 'Sciences économiques');
  await type(page, 'Filière / programme', 'Gestion');
  await type(page, 'Niveau', 'L2');
  await type(page, 'Semestre', 'S1');
  await type(page, 'Université / établissement (facultatif)', 'Université de Lubumbashi');
  await tap(page, 'Continuer');

  // 4. Home and every main tab, as a student would explore the app.
  await expect(page).toHaveURL(/#\/home/, { timeout: 60000 });
  await expect(shown(page, 'Prêt à avancer ?')).toBeVisible();
  await snap(page, '03-home');
  note('home');
  await openTab(page, 'Mes cours', /Cours EduNova|Mes documents|Aucun cours EduNova/);
  await snap(page, '04-courses');
  await openTab(page, 'Réviser', 'Ton plan intelligent');
  await snap(page, '05-revision');
  await openTab(page, 'Calendrier', 'Prochaines échéances');
  await snap(page, '06-calendar');
  await openTab(page, 'Moi', 'EduNova Premium');
  await expect(shown(page, 'Robot Étudiant')).toBeVisible();
  await expect(shown(page, /Sciences économiques · L2 · S1/)).toBeVisible();
  await snap(page, '07-profile');
  await openTab(page, 'Accueil', 'Prêt à avancer ?');

  // 5. Premium with sandbox Mobile Money.
  await openTab(page, 'Moi', 'EduNova Premium');
  // Premium opens on top of the profile tab (the address bar keeps #/profile).
  await tap(page, 'Découvrir');
  await expect(shown(page, 'Passe au niveau supérieur')).toBeVisible();
  await expect(shown(page, /\d+ FC/)).toBeVisible();
  // Flutter merges the plan card into the field's accessible name.
  await type(page, 'Numéro Mobile Money', momoNumber, { exact: false });
  await snap(page, '08-premium-before-payment');
  const checkout = page.waitForResponse(
    (response) => response.url().endsWith('/v1/commerce/checkout') && response.request().method() === 'POST',
  );
  await tap(page, /Payer avec Mobile Money/);
  const checkoutResponse = await checkout;
  expect(checkoutResponse.status()).toBe(200);
  const payment = await checkoutResponse.json();
  expect(payment.provider_reference).toBeTruthy();
  note('checkout', { amount_cdf: payment.amount_cdf, state: payment.state });

  // The student approves on the phone; the operator then notifies EduNova.
  const confirmation = await request.post(`${apiBase}/v1/commerce/webhooks/sandbox-mobile-money`, {
    headers: { 'x-edunova-sandbox-signature': 'valid' },
    data: {
      event_id: `robot-${suffix}`,
      provider_reference: payment.provider_reference,
      state: 'succeeded',
      amount: payment.amount_cdf,
      currency: 'CDF',
      received_at: new Date().toISOString(),
    },
  });
  expect(confirmation.status()).toBe(200);
  note('operator-confirmation', await confirmation.json());

  await expect(shown(page, 'Premium activé. Merci et bonne étude !')).toBeVisible({ timeout: 60000 });
  await expect(shown(page, 'Premium actif')).toBeVisible();
  await snap(page, '09-premium-active');

  // The server agrees with what the student sees.
  const entitlement = await request.get(`${apiBase}/v1/commerce/entitlement`, { headers: auth });
  expect(entitlement.status()).toBe(200);
  expect((await entitlement.json()).premium).toBe(true);
  const receipts = await request.get(`${apiBase}/v1/commerce/receipts`, { headers: auth });
  expect(receipts.status()).toBe(200);
  expect((await receipts.json()).length).toBeGreaterThan(0);
  const sessions = await request.get(`${apiBase}/v1/identity/sessions`, { headers: auth });
  expect(sessions.status()).toBe(200);
  expect((await sessions.json()).filter((item) => item.active).length).toBeGreaterThan(0);
  note('server-checks', { premium: true });

  // 6. Come back later: reopening the app keeps the student signed in.
  await page.goto('/', { waitUntil: 'domcontentloaded' });
  await enableSemantics(page);
  await expect(page).toHaveURL(/#\/home/, { timeout: 120000 });
  await expect(shown(page, 'Prêt à avancer ?')).toBeVisible();
  await openTab(page, 'Moi', 'Premium actif');
  await snap(page, '10-reopened-still-premium');
  note('reopened', { url: page.url() });

  const browserErrors = journal.filter((entry) => entry.step === 'browser-error');
  expect(browserErrors, JSON.stringify(browserErrors)).toHaveLength(0);
});

test('a returning account signs in on a new phone and configures a university in the interface', async ({ page, request }) => {
  const suffix = `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
  const email = `robot-return-${suffix}@example.test`;
  const password = `Robot-${suffix}!`;

  // The account already exists, created earlier on another phone.
  const created = await request.post(`${apiBase}/v1/identity/register`, {
    data: { display_name: 'Robot Revenant', email, password, device_name: 'robot-first-phone' },
  });
  expect(created.status()).toBe(201);

  // A fresh phone opens a shared sign-in link straight to the sign-in screen.
  await page.goto('/#/login', { waitUntil: 'domcontentloaded', timeout: 120000 });
  await enableSemantics(page);
  await expect(shown(page, 'Retrouve ton EduNova')).toBeVisible({ timeout: 120000 });
  await type(page, 'Téléphone ou e-mail', email);
  await type(page, 'Mot de passe', password);
  const login = page.waitForResponse(
    (response) => response.url().endsWith('/v1/identity/login') && response.request().method() === 'POST',
  );
  await tap(page, 'Se connecter');
  const loginResponse = await login;
  expect(loginResponse.status()).toBe(200);
  const auth = { Authorization: `Bearer ${(await loginResponse.json()).access_token}` };
  note('returning-login');

  // No academic path on this phone yet: onboarding comes first.
  await expect(page).toHaveURL(/#\/onboarding/, { timeout: 60000 });
  await expect(shown(page, 'Configure ton parcours')).toBeVisible();
  await snap(page, '11-returning-student-onboarding');
  await type(page, 'Faculté / domaine', 'Sciences');
  await type(page, 'Filière / programme', 'Informatique');
  await type(page, 'Niveau', 'BAC1');
  await type(page, 'Semestre', 'S1');
  await tap(page, 'Continuer');
  await expect(page).toHaveURL(/#\/home/, { timeout: 60000 });

  // University setup, through the real UI and the same API/database as the
  // student robot. No terminal, mocked response, or direct DB write.
  await page.goto('/#/campus', { waitUntil: 'domcontentloaded' });
  await enableSemantics(page);
  await tap(page, 'Créer un établissement');
  // GoRouter push is a native-style navigation; the hash can still point
  // to Campus. Assert the destination screen, then its real API effects.
  await expect(shown(page, 'Configuration Campus')).toBeVisible();
  await expect(shown(page, 'Nouveau Campus')).toBeVisible();
  await tap(page, 'Créer un établissement');
  const institutionName = 'Universite fictive robot ' + suffix;
  const facultyName = 'Faculte Robot Sciences';
  await type(page, 'Nom officiel', institutionName);
  await type(page, 'Identifiant court (ex. institut-demo)', 'gui-' + suffix);
  await type(page, 'Ville', 'Lubumbashi');
  const createInstitution = page.waitForResponse(response =>
    response.url().endsWith('/v1/campus/institutions') && response.request().method() === 'POST');
  await tap(page, 'Enregistrer');
  const institutionResponse = await createInstitution;
  expect(institutionResponse.status()).toBe(200);
  const institution = await institutionResponse.json();
  expect(institution.name).toBe(institutionName);
  await expect(shown(page, institutionName)).toBeVisible();
  await expect(shown(page, '1. Structure académique')).toBeVisible();
  await snap(page, '12-campus-created');

  await tap(page, 'Faculté');
  await type(page, 'Nom', facultyName);
  await type(page, 'Code court', 'SCI');
  const unitsPath = `/v1/campus/institutions/${institution.id}/units`;
  const createFaculty = page.waitForResponse(response =>
    response.url().endsWith(unitsPath) && response.request().method() === 'POST');
  await tap(page, 'Enregistrer');
  const facultyResponse = await createFaculty;
  expect(facultyResponse.status()).toBe(200);
  const faculty = await facultyResponse.json();
  expect(faculty.name).toBe(facultyName);
  expect(faculty.kind).toBe('faculty');
  await expect(shown(page, facultyName)).toBeVisible();
  await snap(page, '13-campus-faculty-created');

  // Re-open the institution link and verify persistence from the API, not
  // merely the pre-reload screen or the POST response.
  const campusSetup = `/#/campus/setup/${institution.id}`;
  await page.goto(campusSetup, { waitUntil: 'domcontentloaded' });
  await enableSemantics(page);
  await expect(shown(page, institutionName)).toBeVisible();
  await expect(shown(page, facultyName)).toBeVisible();
  const persisted = await request.get(apiBase + unitsPath, { headers: auth });
  expect(persisted.status()).toBe(200);
  expect((await persisted.json()).some(row => row.id === faculty.id && row.name === facultyName)).toBe(true);
  await snap(page, '14-campus-persisted');
  note('campus-setup-persisted', { institution: true, faculty: true });

  // Another genuine synthetic institution, not a fabricated missing ID:
  // a deep link must not expose its name or its administrative actions.
  const other = await request.post(`${apiBase}/v1/identity/register`, {
    data: { display_name: 'Robot Autre', email: `robot-other-${suffix}@example.test`,
      password, device_name: 'robot-other-device' },
  });
  expect(other.status()).toBe(201);
  const otherAuth = { Authorization: `Bearer ${(await other.json()).access_token}` };
  const otherCampusResponse = await request.post(`${apiBase}/v1/campus/institutions`, {
    headers: otherAuth, data: { name: 'Campus prive fictif', slug: 'other-' + suffix, country_code: 'CD' },
  });
  expect(otherCampusResponse.status()).toBe(200);
  const otherCampus = await otherCampusResponse.json();
  const denied = await request.get(`${apiBase}/v1/campus/institutions/${otherCampus.id}/units`, { headers: auth });
  expect(denied.status()).toBe(403);
  await page.goto(`/#/campus/setup/${otherCampus.id}`, { waitUntil: 'domcontentloaded' });
  await enableSemantics(page);
  await expect(shown(page, /Accès refusé ou session modifiée/)).toBeVisible();
  await expect(shown(page, otherCampus.name)).toHaveCount(0);
  await expect(control(page, 'Faculté')).toHaveCount(0);
  await snap(page, '15-campus-unauthorized');
  note('campus-setup-other-tenant-denied', { status: denied.status() });
});
