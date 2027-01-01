// Actual browser interactions with real API and PostgreSQL, synthetic fixtures only.
const fs = require('node:fs');
const { test, expect } = require('@playwright/test');

const apiBase = process.env.EDUNOVA_API_URL || 'http://127.0.0.1:8000';
const appBase = process.env.EDUNOVA_ROBOT_APP_URL || 'http://127.0.0.1:8080';
const evidence = 'university-lot3-results';
const desktop = { width: 1440, height: 1000 };
const phone = { width: 360, height: 800 };
const journal = [];
fs.mkdirSync(evidence, { recursive: true });
function note(step, detail = {}) {
  journal.push({ at: new Date().toISOString(), step, ...detail });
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
function syntheticPdf(text) {
  const stream='BT /F1 16 Tf 50 750 Td ('+text+') Tj ET';
  const objects=[
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    '<< /Length '+Buffer.byteLength(stream)+' >>\nstream\n'+stream+'\nendstream',
  ];
  let pdf='%PDF-1.4\n';const offsets=[0];
  for (const [idx,obj] of objects.entries()) {offsets.push(Buffer.byteLength(pdf));pdf+=(idx+1)+' 0 obj\n'+obj+'\nendobj\n';}
  const xref=Buffer.byteLength(pdf);
  pdf+='xref\n0 '+offsets.length+'\n0000000000 65535 f \n'+offsets.slice(1).map(x=>String(x).padStart(10,'0')+' 00000 n \n').join('')+'trailer\n<< /Size '+offsets.length+' /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n';
  return Buffer.from(pdf);
}
async function clicked(page,name) {
  const locator=action(page,name).or(action(page,name,false)).or(page.getByText(name,{exact:false})).or(page.getByLabel(name,{exact:false})).first();
  await reveal(page,locator,name);await locator.click();
}
async function requestAfter(page,method,path,trigger,status=200) {
  const pending=page.waitForResponse(r=>new URL(r.url()).pathname===path&&r.request().method()===method,{timeout:50000});
  await trigger();const response=await pending;expect(response.status(),method+' '+path+': '+await response.text()).toBe(status);
  note('verified-write',{method,path,status});return status===204?null:response.json();
}
async function confirmWrite(page,label,method,path,status=200) {
  await clicked(page,label);
  return requestAfter(page,method,path,()=>tap(page,'Confirmer'),status);
}
async function choose(page,label) {
  await clicked(page,label);
}
async function checkDenied(request,path,headers) {
  const res=await request.get(apiBase+path,{headers});expect(res.status(),path).toBe(403);
  note('negative-permission',{path,status:res.status()});
}
test.afterAll(()=>fs.writeFileSync(evidence+'/journal.json',JSON.stringify(journal,null,2)));

async function dialogForm(p, label, fields, path, method='POST') {
  await tap(p,label); await fill(p,fields);
  return requestAfter(p,method,path,()=>tap(p,'Valider'));
}
async function confirm3(p,label,path) {
  await tap(p,label);return requestAfter(p,'POST',path,()=>tap(p,'Confirmer'));
}
function localTime(offset){
  return new Date(Date.now()+offset*60000+2*3600000).toISOString().slice(0,16).replace('T',' ');
}
test('Lot 3: real teaching, attendance, TP, exams, grades and jury',async({browser,request})=>{
  const fixture=JSON.parse(fs.readFileSync(process.env.LOT3_FIXTURE,'utf8'));
  const {owner,teacher,student,auditor,institution}=fixture, i=institution.id;
  const teach='/v1/teaching/institutions/'+i, delivery='/v1/academic-delivery/institutions/'+i, att='/v1/campus-operations/institutions/'+i, grade='/v1/gradebook/institutions/'+i, jury='/v1/jury/institutions/'+i, ass='/v1/assignments/institutions/'+i;
  const adminSession=await newPage(browser,null,'owner',desktop), teacherSession=await newPage(browser,null,'teacher',desktop), studentSession=await newPage(browser,null,'student',{width:390,height:844});
  const a=adminSession.page,t=teacherSession.page,s=studentSession.page;
  try{
    await login(a,owner);await goto(a,'/campus/pedagogy/'+i);await see(a,'Nouveau cours');
    const course=await dialogForm(a,'Nouveau cours',[['Code du cours','ALG'],['Intitulé','Algèbre fictive']],teach+'/courses');
    await see(a,'Nouveau cours');await tap(a,'Nouvelle offre');await choose(a,'ALG — Algèbre fictive');await choose(a,'Promotion de recette');await choose(a,'Année de recette');
    await type(a,'Intitulé de la classe de cours','Algèbre Lot 3');
    const o=await requestAfter(a,'POST',teach+'/offerings',()=>tap(a,'Valider'));expect(o.id).toBeTruthy();
    await see(a,'Algèbre Lot 3');await clicked(a,'Algèbre Lot 3');
    await tap(a,'Choisir l’UE du programme');await requestAfter(a,'POST',delivery+'/offerings/'+o.id+'/curriculum',()=>choose(a,'Algèbre fictive'));
    await tap(a,'Affecter un enseignant');await requestAfter(a,'POST',teach+'/offerings/'+o.id+'/teachers',()=>choose(a,'Robot teacher'));
    await confirm3(a,'Publier le cours',teach+'/offerings/'+o.id+'/publish');await see(a,'Publié');await shot(a,'01-offre-publiee');
    await login(t,teacher);await goto(t,'/campus/pedagogy/'+i+'/'+o.id);await see(t,'Planifier une séance');
    const sy=await dialogForm(t,'Créer un plan',[['Titre','Plan Algèbre'],['Présentation','Objectifs fictifs']],teach+'/offerings/'+o.id+'/syllabi');
    await dialogForm(t,'Ajouter un chapitre',[['Titre','Matrices'],['Description','Chapitre de recette'],['Durée (minutes)','45']],teach+'/syllabi/'+sy.id+'/topics');
    await login(s,student);await goto(s,'/campus/pedagogy/'+i+'/'+o.id);await see(s,'Plan du cours');await expect(shown(s,'Matrices',true)).toHaveCount(0);
    await confirm3(t,'Approuver le plan',teach+'/syllabi/'+sy.id+'/approve');await goto(s,'/campus/pedagogy/'+i+'/'+o.id,true);await see(s,'Matrices');await shot(s,'02-plan-etudiant');
    const lesson=await dialogForm(t,'Planifier une séance',[['Sujet','Séance fictive'],['Début (AAAA-MM-JJ HH:mm)',localTime(-2)],['Fin (AAAA-MM-JJ HH:mm)',localTime(90)]],teach+'/offerings/'+o.id+'/sessions');
    // The teacher's day: the lesson of the moment is there, one tap from its attendance.
    await goto(t,'/campus/workspace/'+i,true);await see(t,'Vos prochains cours');await see(t,'Séance fictive');await see(t,'Tout est à jour');await shot(t,'02b-journee-enseignant');
    const attPath='/campus/pedagogy/'+i+'/attendance/'+lesson.id;
    await goto(t,attPath);const call=await requestAfter(t,'POST',att+'/attendance',()=>tap(t,'Préparer l’appel'));
    await requestAfter(t,'POST',att+'/attendance/'+call.id+'/open',()=>tap(t,'Ouvrir l’appel'));await see(t,'Afficher le QR dynamique');
    await goto(s,attPath,true);await see(s,'Associer cet appareil');await confirm3(s,'Associer cet appareil',att+'/attendance/devices/bind');
    await tap(s,'Saisir le code de présence');
    const codeResponse=t.waitForResponse(r=>new URL(r.url()).pathname===att+'/attendance/'+call.id+'/qr'&&r.status()===200);
    await tap(t,'Afficher le QR dynamique');
    const code=(await (await codeResponse).json()).token;
    await shot(t,'03-qr-dynamique');
    await type(s,'Code signé fourni par l’enseignant',code);
    await requestAfter(s,'POST',att+'/attendance/'+call.id+'/scan',()=>tap(s,'Valider'));
    await see(s,'Ma présence');await shot(s,'04-presence-mobile');
    await goto(t,attPath,true);await confirm3(t,'Clôturer l’appel',att+'/attendance/'+call.id+'/close');
    await see(t,'Présent');await shot(t,'05-appel-cloture');
    await goto(t,'/campus/pedagogy/'+i+'/'+o.id,true);
    await dialogForm(t,'Terminer',[['Résumé de la séance','Séance effectivement réalisée.']],teach+'/sessions/'+lesson.id+'/complete');
    // Legacy TP workflow is included rather than replaced by a simulated result.
    await goto(t,'/campus/courses/'+i+'/'+o.id);await tap(t,'TP');await tap(t,'Nouveau TP');
    await fill(t,[['Titre du TP','TP matrices fictif'],['Consignes','Calculer la somme des deux matrices.'],['Note maximale','20']]);
    await tap(t,'Ajouter un critère');await type(t,'Critère','Calcul');await type(t,'Points','20');
    const tpPromise=t.waitForResponse(r=>new URL(r.url()).pathname===ass+'/offerings/'+o.id+'/assignments'&&r.request().method()==='POST');
    const publishedPromise=t.waitForResponse(r=>new URL(r.url()).pathname.startsWith(ass+'/assignments/')&&new URL(r.url()).pathname.endsWith('/publish')&&r.request().method()==='POST');
    await tap(t,'Envoyer le TP à la promotion');const tpRes=await tpPromise;expect(tpRes.status()).toBe(200);const tp=await tpRes.json();expect((await publishedPromise).status()).toBe(200);
    note('verified-write',{stepName:'TP create-rubric-publish',assignment:tp.id});
    const tpRoute='/campus/tp/'+i+'/'+tp.id+'?offering='+o.id;
    // On a phone, the student's day shows the work to hand in, and one tap opens it.
    await goto(s,'/campus/workspace/'+i,true);await see(s,', voici votre journée');await see(s,'TP matrices fictif');await shot(s,'05b-journee-etudiant');
    await goto(s,tpRoute,true);await see(s,'TP matrices fictif');
    const answer=s.getByRole('textbox',{name:/Écrivez votre réponse ici/}).or(s.getByLabel(/Écrivez votre réponse ici/)).first();
    await reveal(s,answer,'Réponse du TP');await answer.click();await s.keyboard.type('Résultat fictif : 2 + 3 = 5.');
    const sub=await requestAfter(s,'POST',ass+'/assignments/'+tp.id+'/submissions',()=>tap(s,'Déposer le TP'));await shot(s,'06-tp-depose');
    await goto(t,tpRoute,true);await tap(t,'Fermer les dépôts et corriger');await requestAfter(t,'POST',ass+'/assignments/'+tp.id+'/transition',()=>tap(t,'Fermer les dépôts'));
    await clicked(t,'Élève FICTIF');await type(t,'Note finale sur 20','16');await type(t,'Commentaire pour l’étudiant','Correction manuelle fictive');
    await requestAfter(t,'POST',ass+'/submissions/'+sub.id+'/validate-grade',()=>tap(t,'Valider la note'));
    await goto(t,tpRoute,true);await tap(t,'Publier les résultats');await requestAfter(t,'POST',ass+'/assignments/'+tp.id+'/publish-results',()=>tap(t,'Publier'));
    await goto(s,tpRoute,true);await see(s,'Votre note : 16/20');await shot(s,'07-resultat-tp');
    // Actual gradebook with imported TP (40%) and manual exam (60%).
    const assessmentRoute='/campus/pedagogy/'+i+'/'+o.id+'/assessments';
    await goto(t,assessmentRoute);
    const g=await dialogForm(t,'Créer le carnet de notes',[['Titre','Carnet fictif'],['Seuil de réussite (%)','50']],grade+'/offerings/'+o.id+'/gradebooks');
    await tap(t,'Ajouter une évaluation');await choose(t,'Travail / devoir');await choose(t,'TP matrices fictif');
    await fill(t,[['Intitulé','TP matrices'],['Pondération (%)','40'],['Maximum de points','20']]);const comp1=await requestAfter(t,'POST',grade+'/gradebooks/'+g.id+'/components',()=>tap(t,'Valider'));
    await tap(t,'Ajouter une évaluation');await choose(t,'Examen');
    await fill(t,[['Intitulé','Examen final'],['Pondération (%)','60'],['Maximum de points','20']]);const comp2=await requestAfter(t,'POST',grade+'/gradebooks/'+g.id+'/components',()=>tap(t,'Valider'));
    await tap(t,'Planifier un examen');await choose(t,'Ordinaire');await fill(t,[['Début (AAAA-MM-JJ HH:mm)',localTime(60)],['Fin (AAAA-MM-JJ HH:mm)',localTime(180)],['Salle','Salle A'],['Consignes','Recette fictive']]);
    const exam=await requestAfter(t,'POST',grade+'/gradebooks/'+g.id+'/components/'+comp2.id+'/exam-sessions',()=>tap(t,'Valider'));
    await goto(s,assessmentRoute,true);await see(s,'Aucun résultat publié');await see(s,'Examen final');await shot(s,'08-examen-sans-notes');
    await confirm3(t,'Ouvrir la saisie',grade+'/gradebooks/'+g.id+'/open');
    await confirm3(t,'Importer les résultats du TP',grade+'/gradebooks/'+g.id+'/components/'+comp1.id+'/import-assignment-results');
    // Use the named control so a lazily rendered or reordered component
    // cannot cause the robot to enter marks in the wrong assessment.
    await tap(t,'Saisir une note : Examen final');
    await choose(t,'Élève FICTIF • '+fixture.matricule);await choose(t,'Présent');
    await type(t,/^Points sur 20(?:\.0)?$/,'18');await requestAfter(t,'PUT',grade+'/gradebooks/'+g.id+'/components/'+comp2.id+'/mark',async()=>{await tap(t,'Valider');await choose(t,'Valider la note');});
    await confirm3(t,'Clôturer l’examen',grade+'/exam-sessions/'+exam.id+'/transition');
    await confirm3(t,'Verrouiller le carnet',grade+'/gradebooks/'+g.id+'/lock');
    await confirm3(t,'Publier les résultats',grade+'/gradebooks/'+g.id+'/publish');
    await goto(s,assessmentRoute,true);await see(s,'86.00 %');await shot(s,'09-resultat-officiel-mobile');
    await goto(s,'/campus/workspace/'+i,true);await see(s,'Tout est remis');await see(s,'Nouvelles cotes');await see(s,'17,2 / 20');await shot(s,'09b-journee-etudiant');
    await shot(t,'10-carnet-publie');
    // Jury evaluates the canonical ECUE, then votes, locks, generates and publishes.
    await goto(a,'/campus/jury/'+i);await tap(a,'Créer une session de jury');await choose(a,'Promotion de recette • Année de recette • Programme de recette');
    await choose(a,'Dans l’UE et dans le semestre');await choose(a,'Satisfaction, Distinction, Grande distinction');
    await fill(a,[['Nom de la session','Jury fictif'],['Crédits minimum exigés','3'],['Quorum de membres votants','1']]);
    const j=await requestAfter(a,'POST',jury+'/sessions',()=>tap(a,'Valider'));
    await goto(a,'/campus/jury/'+i+'/'+j.id);await tap(a,'Nommer un membre');await choose(a,'Robot owner');await choose(a,'Président');await requestAfter(a,'POST',jury+'/sessions/'+j.id+'/members',()=>choose(a,'Avec droit de vote'));
    // The day of whoever runs the jury names the next step.
    await goto(a,'/campus/workspace/'+i,true);await see(a,'Ce qui bloque');await see(a,'1 jury en cours');await shot(a,'10b-vue-ensemble');
    await tap(a,'Détail du travail');await see(a,'Jurys en cours');await see(a,'Résultats à calculer');await shot(a,'10c-journee-jury');
    await goto(a,'/campus/jury/'+i+'/'+j.id);
    await dialogForm(a,'Évaluer le dossier',[['Motif de la délibération','Résultats officiels vérifiés']],jury+'/sessions/'+j.id+'/evaluate');
    await tap(a,'Voter');await choose(a,'Approuver');await type(a,'Justification obligatoire','Conforme à la règle de recette');await requestAfter(a,'POST',jury+'/sessions/'+j.id+'/votes',()=>tap(a,'Valider'));
    await goto(s,'/campus/jury/'+i,true);await see(s,'Aucune décision de jury publiée');
    await confirm3(a,'Verrouiller la délibération',jury+'/sessions/'+j.id+'/lock');await requestAfter(a,'POST',jury+'/sessions/'+j.id+'/minutes',()=>tap(a,'Générer le procès-verbal'));
    await confirm3(a,'Publier les décisions',jury+'/sessions/'+j.id+'/publish');await shot(a,'11-jury-publie');
    await tap(a,'Grille et palmarès');await see(a,'17,20 / 20');await see(a,'Grande distinction');await see(a,'Enregistrer le palmarès (PDF)');await shot(a,'11b-grille-palmares');
    const palmares=await request.get(apiBase+jury+'/sessions/'+j.id+'/documents/palmares.pdf',{headers:owner.auth});expect(palmares.status()).toBe(200);expect((await palmares.body()).subarray(0,4).toString()).toBe('%PDF');
    await checkDenied(request,jury+'/sessions/'+j.id+'/grid',student.auth);
    await goto(s,'/campus/jury/'+i,true);await see(s,'Réussite');await shot(s,'12-decision-jury-mobile');
    await checkDenied(request,jury+'/sessions/'+j.id+'/board',student.auth);
    await checkDenied(request,grade+'/offerings/'+o.id+'/gradebook',student.auth);
    await checkDenied(request,jury+'/sessions',teacher.auth);
    await studentSession.context.setOffline(true);await tap(s,'Actualiser');await see(s,'Réessayer');await expect(shown(s,'Réussite')).toHaveCount(0);await shot(s,'13-offline-refus');await studentSession.context.setOffline(false);
    await tap(s,'Réessayer');await see(s,'Réussite');
    const official=await api(request,'GET',jury+'/my-decisions',student.auth);expect(official[0].outcome.decision).toBe('pass');
    const result=await api(request,'GET',grade+'/offerings/'+o.id+'/my-assessment',student.auth);expect(result.result.percent).toBe(86);
    note('verified-final-state',{student:fixture.student_record,attendance:call.id,assignment:tp.id,result:result.result.percent,jury:official[0].outcome.decision});
    expect(journal.filter(n=>n.step==='browser-error')).toEqual([]);
  }finally{await adminSession.context.close();await teacherSession.context.close();await studentSession.context.close();}
});
