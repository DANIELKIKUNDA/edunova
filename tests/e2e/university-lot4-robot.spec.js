// Actual browser interactions with real API and PostgreSQL, synthetic fixtures only.
const fs = require('node:fs');
const { test, expect } = require('@playwright/test');

const apiBase = process.env.EDUNOVA_API_URL || 'http://127.0.0.1:8000';
const appBase = process.env.EDUNOVA_ROBOT_APP_URL || 'http://127.0.0.1:8080';
const evidence = 'university-lot4-results';
const desktop = { width: 1440, height: 1000 };
const phone = { width: 360, height: 800 };
const journal = [];
fs.mkdirSync(evidence, { recursive: true });
function note(step, detail = {}) {
  journal.push({ at: new Date().toISOString(), step, ...detail });
  fs.writeFileSync(evidence+'/journal-progress.json',JSON.stringify({synthetic:true,journal},null,2));
}
async function shot(page, name) {
  await page.screenshot({ path: `${evidence}/${name}.png`, fullPage: false });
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
  // Contexts are created manually, so apply bounded action defaults to each page.
  page.setDefaultTimeout(20000);
  page.setDefaultNavigationTimeout(120000);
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
  const email = `lot2-${role}-${suffix}@example.test`;
  const password = `Lot2-Robot-${suffix}!`;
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

test('real cashier, student and finance officer; partial payment, replay, reconciliation and offline refusal', async ({browser,request})=>{
  const fixture=JSON.parse(fs.readFileSync(process.env.LOT4_FIXTURE,'utf8'));
  const base='/v1/student-finance/institutions/'+fixture.institution.id;
  const route='/campus/finance/'+fixture.institution.id;
  const ctx=await browser.newContext({viewport:desktop,locale:'fr-FR',timezoneId:'Africa/Lubumbashi'});
  const cashier=await ctx.newPage();
  await login(cashier,fixture.cashier);
  // The cashier's day: a closed drawer and late fees, then one tap to the drawer.
  await goto(cashier,'/campus/workspace/'+fixture.institution.id);
  await see(cashier,'Votre caisse est fermée');
  await see(cashier,'Frais en retard');
  await shot(cashier,'00-cashier-day');
  await goto(cashier,route+'?section=caisse');
  await see(cashier,'Ouvrir ma caisse');
  await goto(cashier,route);
  await see(cashier,'Pilotage financier');
  await see(cashier,'Recouvrement par étudiant');
  await shot(cashier,'01-cashier-dashboard');
  await tap(cashier,'Caisse');
  await uiForm(cashier,'Ouvrir ma caisse',[['Devise','Franc congolais (CDF)',true],['Fond d’ouverture','10']], 'POST',base+'/cash-sessions/open','Confirmer en ligne');
  await see(cashier,'Caisse ouverte');
  await tap(cashier,'Recouvrement');
  await see(cashier,'FICTIF Élève');
  await shown(cashier,'FICTIF Élève').click();
  await see(cashier,'Dossier financier');
  const receipt=await uiForm(cashier,'Encaisser en espèces',[['Montant en CDF','1250'],['Référence unique à conserver','LOT4-ROBOT-CASH']], 'POST',base+'/payments','Confirmer en ligne');
  await see(cashier,receipt.reference);
  await shot(cashier,'02-cashier-receipt-and-balance');
  const replay=await api(request,'POST',base+'/payments',fixture.cashier.auth,{student_id:fixture.student_record,amount_minor:125000,currency:'CDF',method:'cash',external_reference:'LOT4-ROBOT-CASH'});
  expect(replay.id).toBe(receipt.id);
  await api(request,'POST',base+'/payments',fixture.cashier.auth,{student_id:fixture.student_record,amount_minor:1,currency:'CDF',method:'mobile_money',external_reference:'FAKE'},422);
  await api(request,'GET','/v1/student-finance/institutions/'+fixture.other+'/board',fixture.cashier.auth,undefined,403);
  await tap(cashier,'Caisse');
  await uiForm(cashier,'Clôturer ma caisse',[['Montant physique compté','1260']], 'POST',base+'/cash-sessions/close','Confirmer en ligne');
  await see(cashier,'Clôturé');
  await shot(cashier,'03-closed-drawer');
  await ctx.close();
  const studentCtx=await browser.newContext({viewport:phone,locale:'fr-FR',timezoneId:'Africa/Lubumbashi'});
  const studentPage=await studentCtx.newPage();
  await login(studentPage,fixture.student);
  await goto(studentPage,route);
  await see(studentPage,'Mon compte étudiant');
  await see(studentPage,receipt.reference);
  const own=await api(request,'GET',base+'/my-finance',fixture.student.auth);
  expect(own.balances_by_currency.CDF).toBe(175000);
  await shot(studentPage,'04-student-own-mobile-receipt');
  const pdfWait=studentPage.waitForResponse(r=>new URL(r.url()).pathname===base+'/receipts/'+receipt.id+'/pdf',{timeout:45000});
  await tap(studentPage,'Ouvrir le reçu PDF');
  const pdf=await pdfWait;
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()['cache-control']).toBe('no-store');
  expect((await pdf.body()).subarray(0,5).toString()).toBe('%PDF-');
  await see(studentPage,receipt.reference+'.pdf');
  await shot(studentPage,'04b-official-pdf');
  const downloadWait=studentPage.waitForEvent('download',{timeout:30000});
  await tap(studentPage,'Télécharger le PDF');
  const downloaded=await downloadWait;
  expect(downloaded.suggestedFilename()).toContain(receipt.reference);
  const pdfFile=await downloaded.path();
  expect(fs.readFileSync(pdfFile).subarray(0,5).toString()).toBe('%PDF-');
  note('receipt-downloaded', { filename: downloaded.suggestedFilename(), byteLength: fs.statSync(pdfFile).size });
  await tap(studentPage,'Fermer');
  await goto(studentPage, route, true);
  await see(studentPage,receipt.reference);
  await api(request,'GET',base+'/board',fixture.student.auth,undefined,403);
  await studentCtx.setOffline(true);
  await tap(studentPage,'Actualiser les finances');
  await see(studentPage,'Réessayer');
  await expect(shown(studentPage,receipt.reference)).toHaveCount(0);
  await studentCtx.close();
  const officerCtx=await browser.newContext({viewport:desktop,locale:'fr-FR',timezoneId:'Africa/Lubumbashi'});
  const officer=await officerCtx.newPage();
  await login(officer,fixture.officer);
  await goto(officer,route);
  await see(officer,'Pilotage financier');
  await tap(officer,'Barèmes');
  const schedule=await uiForm(officer,'Nouveau barème',[
    ['Intitulé','Barème robot complémentaire'],['Programme','Informatique fictive',true],
    ['Année académique','Année de recette',true],['Devise','Franc congolais (CDF)',true]
  ],'POST',base+'/schedules','Confirmer en ligne');
  await see(officer,'Barème robot complémentaire');
  // Flutter ListTile exposes a single button named title + status/currency.
  // Select that actual rendered control and require the real detail request.
  const draftDetail=await requiredResponse(officer,'GET',base+'/schedules/'+schedule.id,'Barème robot complémentaire Brouillon · CDF');
  expect(draftDetail.schedule.id).toBe(schedule.id);
  expect(draftDetail.schedule.state).toBe('draft');
  note('fee-schedule-selected', { schedule: schedule.id });
  await uiForm(officer,'Ajouter un frais',[['Code','ROB'],['Libellé','Frais robot'],['Montant','500'],['Échéance AAAA-MM-JJ','2027-02-01']], 'POST',base+'/schedules/'+schedule.id+'/items','Confirmer en ligne');
  await uiForm(officer,'Publier le barème',[], 'POST',base+'/schedules/'+schedule.id+'/publish','Confirmer en ligne');
  await see(officer,'Frais robot');
  note('fee-schedule-published', { schedule: schedule.id });
  await shot(officer,'05a-published-fee-schedule');
  await tap(officer,'Recouvrement');
  await see(officer,'FICTIF Élève');
  await shown(officer,'FICTIF Élève').click();
  await uiForm(officer,'Affecter un barème', [['Barème publié','Barème robot complémentaire',true],['Inscription',fixture.academic_year,true]],'POST',base+'/schedules/'+schedule.id+'/assess','Confirmer en ligne');
  const plan=await uiForm(officer,'Créer un échéancier',[
    ['Inscription',fixture.academic_year,true],['Intitulé','Échéancier robot'],['Motif','Accord fictif'],
    ['Montant 1','1250'],['Échéance 1 AAAA-MM-JJ','2027-02-01'],['Montant 2','1000'],['Échéance 2 AAAA-MM-JJ','2027-03-01']
  ], 'POST',base+'/payment-plans','Confirmer en ligne');
  expect(plan.plan.currency).toBe('CDF');
  expect(plan.lines.map(x=>x.amount_minor)).toEqual([125000,100000]);
  note('payment-plan-created', { plan: plan.plan.id, amounts: plan.lines.map(x=>x.amount_minor) });
  await see(officer,'Échéancier robot');
  await shot(officer,'05b-payment-plan');
  await tap(officer,'Mobile Money');
  await see(officer,'Rapprochement Mobile Money');
  await uiForm(officer,'Rapprocher',[['Statut observé','Confirmé par fournisseur',true],['Justification','Observation fictive sans règlement']], 'POST','/v1/payments/institutions/'+fixture.institution.id+'/intents/'+fixture.intent+'/reconcile','Confirmer en ligne');
  await see(officer,'Écart à examiner');
  await shot(officer,'05-finance-reconciliation');
  const final=await api(request,'GET',base+'/students/'+fixture.student_record+'/finance-detail',fixture.officer.auth);
  expect(final.balances_by_currency.CDF).toBe(225000);
  expect(final.payment_plans[0].plan.id).toBe(plan.plan.id);
  expect(final.receipts).toHaveLength(1);
  await officerCtx.close();

  // The registrar finds the student, reads the file, and never receives an amount.
  const registrarCtx=await browser.newContext({viewport:desktop,locale:'fr-FR',timezoneId:'Africa/Lubumbashi'});
  const registrar=await registrarCtx.newPage();
  await login(registrar,fixture.registrar);
  const file=await api(request,'GET','/v1/student-overview/institutions/'+fixture.institution.id+'/students/'+fixture.student_record,fixture.registrar.auth);
  expect(Object.keys(file.finance)).toEqual(['up_to_date']);
  await goto(registrar,'/campus/student-search/'+fixture.institution.id);
  await type(registrar,'Nom, matricule ou téléphone',fixture.matricule);
  await tap(registrar,'Lancer la recherche');
  await see(registrar,'FICTIF');
  await shot(registrar,'06-registrar-search');
  await goto(registrar,'/campus/student-search/'+fixture.institution.id+'/student/'+fixture.student_record);
  await see(registrar,fixture.matricule);
  await see(registrar,'Crédits validés');
  await shot(registrar,'07-registrar-student-overview');
  await tap(registrar,'Frais');
  await see(registrar,'réservés aux finances');

  // The day of work: a student's request is seen, taken, accepted and answered on screen.
  const desk='/v1/service-desk/institutions/'+fixture.institution.id+'/requests';
  const asked=await api(request,'POST',desk,fixture.student.auth,{student_id:fixture.student_record,kind:'admin_correction',subject:'Correction fictive du nom',details:'Une lettre manque'});
  await goto(registrar,'/campus/workspace/'+fixture.institution.id);
  await see(registrar,', voici le travail du jour');
  await shot(registrar,'07a-day-of-work');
  await goto(registrar,'/campus/help-desk/'+fixture.institution.id);
  await see(registrar,'Correction fictive du nom');
  await requiredResponse(registrar,'POST',desk+'/'+asked.id+'/transition','Prendre en charge');
  await requiredResponse(registrar,'POST',desk+'/'+asked.id+'/transition','Accepter');
  await tap(registrar,'Répondre et terminer');
  await type(registrar,'Réponse à l’étudiant','Nom corrigé');
  const answered=await requiredResponse(registrar,'POST',desk+'/'+asked.id+'/settle','Valider');
  expect(answered.state).toBe('fulfilled');
  await see(registrar,'Aucune demande ici');
  await shot(registrar,'07a-help-desk-empty');

  const ownerCtx=await browser.newContext({viewport:desktop,locale:'fr-FR',timezoneId:'Africa/Lubumbashi'});
  const owner=await ownerCtx.newPage();
  await login(owner,fixture.owner);
  // The institution adapts the role: a renamed function and one more box, obeyed at once.
  const access='/v1/access/institutions/'+fixture.institution.id;
  const settings=await api(request,'GET',access+'/settings',fixture.owner.auth);
  const role=settings.profiles.find(p=>p.key==='registrar');
  await api(request,'GET',access+'/settings',fixture.registrar.auth,undefined,403);
  await api(request,'PUT',access+'/profiles/registrar',fixture.owner.auth,{title:'Appariteur central',permissions:[...role.permissions,'student.finance'],expected_version:role.row_version});
  await goto(registrar,'/campus/student-search/'+fixture.institution.id+'/student/'+fixture.student_record,true);
  await see(registrar,fixture.matricule);
  await tap(registrar,'Frais');
  await see(registrar,'Reste à payer');
  await goto(registrar,'/campus/workspace/'+fixture.institution.id);
  await see(registrar,'Appariteur central');
  // A hold set by hand stops the student, says why, and is lifted with a reason.
  const holds='/v1/student-holds/institutions/'+fixture.institution.id;
  const held=await api(request,'POST',holds+'/students/'+fixture.student_record+'/holds',fixture.owner.auth,{reason:'Pièce fictive manquante',processes:['transcript'],expires_on:null});
  await goto(registrar,'/campus/student-search/'+fixture.institution.id+'/student/'+fixture.student_record,true);
  await see(registrar,'Pièce fictive manquante');
  await shot(registrar,'07b-hold-on-file');
  await goto(owner,'/campus/student-search/'+fixture.institution.id+'/student/'+fixture.student_record+'/holds');
  await see(owner,'Pièce fictive manquante');
  await shot(owner,'07c-holds');
  await api(request,'POST',holds+'/students/'+fixture.student_record+'/holds/'+held.id+'/release',fixture.owner.auth,{note:'Pièce reçue'});
  await registrarCtx.close();
  await goto(owner,'/campus/access-settings/'+fixture.institution.id);
  await see(owner,'Appariteur central');
  await shot(owner,'08-functions');
  await tap(owner,'Règles');
  await see(owner,'La délivrance d’un relevé de cotes');
  await shot(owner,'09-hold-rules');
  await ownerCtx.close();
  fs.writeFileSync(evidence+'/journal.json',JSON.stringify({synthetic:true,balance_minor:225000,receipts:1,journal},null,2));
});
