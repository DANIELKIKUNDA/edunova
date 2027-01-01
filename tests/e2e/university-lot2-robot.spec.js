// Real admissions browser acceptance, only fictitious data.
const fs = require('node:fs');
const { test, expect } = require('@playwright/test');

const apiBase = process.env.EDUNOVA_API_URL || 'http://127.0.0.1:8000';
const appBase = process.env.EDUNOVA_ROBOT_APP_URL || 'http://127.0.0.1:8080';
const evidence = 'university-lot2-results';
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

test('Lot 2: campagne, candidature, correction, décision, commission, matricule et réinscription sur PostgreSQL',async({browser,request})=>{
  const suffix=Date.now().toString(36);const owner=await newAccount(request,suffix,'owner'), candidate=await newAccount(request,suffix,'candidate');
  const faculty=await newAccount(request,suffix,'faculty_admin'), other=await newAccount(request,suffix,'other');
  const institution=await api(request,'POST','/v1/campus/institutions',owner.auth,{name:'Institut fictif Lot 2',slug:'lot2-'+suffix,city:'Lubumbashi'});
  const i=institution.id, campus='/v1/campus/institutions/'+i, acad='/v1/academic/institutions/'+i+'/curricula',
    catalog='/v1/admissions-catalog/institutions/'+i+'/campaigns', center='/v1/admission-center/institutions/'+i, records='/v1/student-records/institutions/'+i+'/students';
  // Foundation fixture: Lot 1's structure is already independently UI-tested.
  const f=await api(request,'POST',campus+'/units',owner.auth,{kind:'faculty',name:'Sciences fictives',code:'SCI'});
  const f2=await api(request,'POST',campus+'/units',owner.auth,{kind:'faculty',name:'Droit fictif',code:'DRO'});
  const program=await api(request,'POST',campus+'/units',owner.auth,{kind:'program',name:'Informatique fictive',code:'INFO',parent_id:f.id});
  const year=await api(request,'POST',campus+'/periods',owner.auth,{kind:'academic_year',name:'Année A',starts_on:'2026-09-01',ends_on:'2027-08-31'});
  const year2=await api(request,'POST',campus+'/periods',owner.auth,{kind:'academic_year',name:'Année B',starts_on:'2027-09-01',ends_on:'2028-08-31'});
  const makeCurriculum=async(y,version)=>{
    const cur=await api(request,'POST',acad,owner.auth,{program_unit_id:program.id,effective_academic_year_id:y.id,code:'INFO',title:'Cours fictifs '+version,version});
    await api(request,'POST',acad+'/'+cur.id+'/courses',owner.auth,{semester:1,ue_code:'UE1',code:'ALG'+version,title:'Algèbre fictive',credits:3,total_hours:30});
    const updated=await api(request,'GET',acad+'/'+cur.id,owner.auth);
    await api(request,'POST',acad+'/'+cur.id+'/publish?expected_version='+updated.curriculum.row_version,owner.auth);
    return cur;
  };
  const c1=await makeCurriculum(year,1),c2=await makeCurriculum(year2,2);
  const co1=await api(request,'POST',campus+'/cohorts',owner.auth,{program_unit_id:program.id,academic_period_id:year.id,name:'Promotion A',level:'BAC1'});
  const co2=await api(request,'POST',campus+'/cohorts',owner.auth,{program_unit_id:program.id,academic_period_id:year2.id,name:'Promotion B',level:'BAC2'});
  await api(request,'POST',acad+'/'+c1.id+'/cohorts/'+co1.id,owner.auth);
  await api(request,'POST',acad+'/'+c2.id+'/cohorts/'+co2.id,owner.auth);
  for (const [account,unit] of [[faculty,f],[other,f2]]) {
    await api(request,'POST',campus+'/members/invitations',owner.auth,{account_id:account.id,role:'faculty_admin',unit_id:unit.id});
    await api(request,'POST',campus+'/members/accept',account.auth);
  }
  const staffSession=await newPage(browser,null,'owner',desktop), candidateSession=await newPage(browser,null,'candidate',{width:390,height:844});
  const staff=staffSession.page, mobile=candidateSession.page;
  try {
    await login(staff,owner);await goto(staff,'/campus/admissions/'+i);await see(staff,'Nouvelle campagne');
    await tap(staff,'Nouvelle campagne');
    await pick(staff,'Maquette publiée · filière et année','Informatique fictive · Année A · Cours fictifs 1 v1');
    await type(staff,'Titre','Admissions fictives');await type(staff,'Code public (sans espace)','admissions-fictives');
    await pick(staff,'Modalité des études','Hybride');
    const campaign=await requestAfter(staff,'POST',catalog,()=>tap(staff,'Enregistrer'));expect(campaign.study_mode).toBe('hybrid');
    await see(staff,'Admissions fictives');await shot(staff,'01-campagne-brouillon');
    await tap(staff,'Modifier la campagne');await type(staff,'Présentation','Présentation de recette fictive');
    await requestAfter(staff,'PATCH',catalog+'/'+campaign.id,()=>tap(staff,'Enregistrer'));
    await see(staff,'Présentation de recette fictive');
    await tap(staff,'Ajouter une condition');await type(staff,'Code','TEMP');await type(staff,'Libellé','Condition temporaire');
    const temporary=await requestAfter(staff,'POST',catalog+'/'+campaign.id+'/requirements',()=>tap(staff,'Ajouter'));
    await confirmWrite(staff,'Supprimer la condition','DELETE',catalog+'/'+campaign.id+'/requirements/'+temporary.id,204);
    await tap(staff,'Ajouter une condition');await type(staff,'Code','DIPLOME');await type(staff,'Libellé','Diplôme fictif');
    await requestAfter(staff,'POST',catalog+'/'+campaign.id+'/requirements',()=>tap(staff,'Ajouter'));
    await see(staff,'Diplôme fictif');
    await tap(staff,'Vérifier avant publication');await see(staff,'Publication autorisée par le serveur');await shot(staff,'02-validation');
    await confirmWrite(staff,'Publier la campagne','POST',catalog+'/'+campaign.id+'/publish');
    await see(staff,'Publiée');
    await login(mobile,candidate);await goto(mobile,'/admissions');await see(mobile,'Trouver une campagne');
    await type(mobile,'Code public de l’établissement',institution.slug);await tap(mobile,'Rechercher les admissions');await see(mobile,campaign.title);
    await tap(mobile,'Commencer la candidature');await type(mobile,'Nom *','CANDIDAT FICTIF');await type(mobile,'Prénom(s) et postnom *','Test Lot Deux');
    const application=await requestAfter(mobile,'POST','/v1/admissions/applications',()=>tap(mobile,'Enregistrer'),201);
    const path='/v1/admissions/applications/'+application.id;
    await see(mobile,'Diplôme fictif');await shot(mobile,'03-dossier-mobile');
    // Official validation refuses incomplete submission, no mock.
    await confirmWrite(mobile,'Soumettre le dossier','POST',path+'/submit',422);
    await see(mobile,'Complétez les informations',false);await tap(mobile,'Actualiser');
    await see(mobile,'Diplôme fictif');
    async function upload(name,content){
      const picker=mobile.waitForEvent('filechooser');
      await tap(mobile,'Ajouter / remplacer la pièce');
      const file=await picker;
      const done=mobile.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname.includes(path+'/uploads/')&&new URL(r.url()).pathname.endsWith('/complete'),{timeout:60000});
      await file.setFiles({name,mimeType:'application/pdf',buffer:syntheticPdf(content)});
      const r=await done;expect(r.status(),await r.text()).toBe(200);
      await see(mobile,name);note('document-upload-ui',{name});
    }
    await tap(mobile,'Modifier mes informations');await type(mobile,'Ville','Lubumbashi fictive');
    await requestAfter(mobile,'PATCH',path,()=>tap(mobile,'Enregistrer'));
    await upload('diplome-a-supprimer.pdf','PIECE FICTIVE A SUPPRIMER');
    const old=await api(request,'GET',path,candidate.auth);
    await confirmWrite(mobile,'Supprimer la pièce','DELETE',path+'/documents/'+old.documents.find(x=>x.original_name==='diplome-a-supprimer.pdf').id,204);
    await upload('diplome-initial.pdf','PIECE FICTIVE INITIALE');
    for(let j=0;j<2;j++){ await tap(mobile,'Lire et accepter');await requestAfter(mobile,'POST',path+'/consents',()=>tap(mobile,'Confirmer'),201);await see(mobile,'Déclaration enregistrée'); }
    const submitted=await confirmWrite(mobile,'Soumettre le dossier','POST',path+'/submit');
    expect(submitted.state).toBe('submitted');await see(mobile,'Soumis');await shot(mobile,'04-soumission');
    await goto(staff,'/campus/admissions/'+i+'/queue');await see(staff,'CANDIDAT FICTIF Test Lot Deux');await shot(staff,'05-file-admissions');
    const review=await requestAfter(staff,'POST',center+'/applications/'+application.id+'/intake',()=>tap(staff,'Ouvrir le dossier CANDIDAT FICTIF Test Lot Deux'));
    const reviewPath=center+'/reviews/'+review.id;
    await see(staff,'Instruction du dossier');
    await tap(staff,'Attribuer le dossier');await requestAfter(staff,'POST',reviewPath+'/assign',()=>choose(staff,'Robot owner · owner'));
    await see(staff,'diplome-initial.pdf');await tap(staff,'Consulter la pièce');await see(staff,'Pièce confidentielle');await see(staff,'PDF chargé',true);await staff.waitForTimeout(1500);await shot(staff,'06-preview-pdf');await tap(staff,'Retour');await semantics(staff);
    const reviewDetail=await api(request,'GET',reviewPath,owner.auth);const doc=reviewDetail.documents[0];
    await tap(staff,'À corriger');await type(staff,'Motif de vérification','Pièce de recette à remplacer');
    await requestAfter(staff,'PUT',reviewPath+'/documents/'+doc.id,()=>tap(staff,'Confirmer'));
    await tap(staff,'Demander une correction');await type(staff,'Motif obligatoire','Remplacer la pièce initiale');
    await requestAfter(staff,'POST',reviewPath+'/request-correction',()=>tap(staff,'Confirmer'));
    await see(staff,'En attente de resoumission');
    await checkDenied(request,reviewPath,other.auth);
    await checkDenied(request,reviewPath+'/documents/'+doc.id+'/content',other.auth);
    await checkDenied(request,records,faculty.auth);
    await goto(mobile,'/admissions/application/'+application.id,true);await see(mobile,'Remplacer la pièce initiale');
    await upload('diplome-corrige.pdf','PIECE FICTIVE CORRIGEE');await confirmWrite(mobile,'Soumettre le dossier','POST',path+'/submit');
    await see(mobile,'Soumis');await goto(staff,'/campus/admissions/'+i+'/review/'+review.id,true);
    await see(staff,'diplome-corrige.pdf');
    const corrected=await api(request,'GET',reviewPath,owner.auth);
    await tap(staff,'Accepter');await requestAfter(staff,'PUT',reviewPath+'/documents/'+corrected.documents[0].id,()=>tap(staff,'Confirmer'));
    await confirmWrite(staff,'Marquer le dossier complet','POST',reviewPath+'/complete');await see(staff,'Complet');await shot(staff,'07-dossier-complet');
    await goto(staff,'/campus/admission-committees/'+i);await tap(staff,'Nouvelle commission');
    await choose(staff,campaign.title);await type(staff,'Nom de la commission','Commission fictive');await pick(staff,'Président','Robot owner');
    const committee=await requestAfter(staff,'POST',center+'/committees',()=>tap(staff,'Créer la commission'));
    await see(staff,'Commission fictive');await tap(staff,'Voter');await choose(staff,'Admettre');
    await requestAfter(staff,'POST',center+'/committees/'+committee.id+'/reviews/'+review.id+'/vote',()=>tap(staff,'Confirmer'));
    await tap(staff,'Résultats');await see(staff,'Quorum atteint');await shot(staff,'08-commission');await tap(staff,'Fermer');
    await goto(staff,'/campus/admissions/'+i+'/review/'+review.id);
    await tap(staff,'Décision : Admis');
    const admitted=await requestAfter(staff,'POST',reviewPath+'/decision',()=>tap(staff,'Confirmer'));expect(admitted.state).toBe('admitted');
    await tap(staff,'Matriculer et inscrire');await choose(staff,'Promotion A · Année A');
    const student=await requestAfter(staff,'POST',records,()=>tap(staff,'Confirmer'));
    expect(student.matricule).toBeTruthy();await see(staff,student.matricule);await shot(staff,'09-matricule-dossier');
    const dossierPath=records+'/'+student.id;
    const d=await api(request,'GET',dossierPath,owner.auth);expect(d.registrations.length).toBe(1);
    await tap(staff,'Corriger l’identité');await type(staff,'Prénoms et postnom','Test Lot Deux corrigé');await type(staff,'Motif obligatoire','Correction administrative fictive');
    await requestAfter(staff,'POST',dossierPath+'/identity-corrections',()=>tap(staff,'Enregistrer la correction'));
    await see(staff,'CANDIDAT FICTIF Test Lot Deux corrigé');
    await tap(staff,'Modifier l’état du dossier');await choose(staff,'Suspendu');await type(staff,'Motif obligatoire','Suspension académique fictive');
    await requestAfter(staff,'POST',dossierPath+'/state',()=>tap(staff,'Confirmer'));
    await tap(staff,'Modifier l’état du dossier');await choose(staff,'Actif');await type(staff,'Motif obligatoire','Réactivation académique fictive');
    await requestAfter(staff,'POST',dossierPath+'/state',()=>tap(staff,'Confirmer'));
    await tap(staff,'Modifier l’état de l’inscription');await choose(staff,'Clôturée');await type(staff,'Motif obligatoire','Année fictive clôturée');
    await requestAfter(staff,'POST',dossierPath+'/registrations/'+d.registrations[0].id+'/state',()=>tap(staff,'Confirmer'));
    await tap(staff,'Réinscrire à une année');await choose(staff,'Promotion B · Année B');
    // No jury has judged this fictitious year: the office may go on, for a written reason.
    await requestAfter(staff,'POST',dossierPath+'/registrations',()=>tap(staff,'Confirmer'),422);
    await see(staff,'Ce choix ne suit pas la décision du jury',false);await type(staff,'Motif obligatoire','Décision fictive du conseil');
    await requestAfter(staff,'POST',dossierPath+'/registrations',()=>tap(staff,'Confirmer'));
    const enrolled=await api(request,'GET',dossierPath,owner.auth);expect(enrolled.student.matricule).toBe(student.matricule);expect(enrolled.registrations.length).toBe(2);
    expect(enrolled.registrations.map(r=>r.academic_year_name).sort()).toEqual(['Année A','Année B']);
    await see(staff,'Année A');await see(staff,'Année B');
    await shot(staff,'10-reinscription');
    await goto(mobile,'/campus/my-student-record/'+i,true);await see(mobile,student.matricule);await see(mobile,'Année A');await see(mobile,'Année B');await shot(mobile,'11-dossier-etudiant-mobile');
    await candidateSession.context.setOffline(true);await tap(mobile,'Actualiser');await see(mobile,'Connexion',false);
    await shot(mobile,'12-offline-refus');await candidateSession.context.setOffline(false);await tap(mobile,'Actualiser');await see(mobile,student.matricule);
    // A separate real applicant retracts a draft; no changes to the admitted dossier.
    const withdrawn=await newAccount(request,suffix,'withdrawn');
    const withdrawalSession=await newPage(browser,null,'withdrawn',{width:390,height:844});
    try {
      const p=withdrawalSession.page;
      await login(p,withdrawn);await goto(p,'/admissions');await see(p,'Trouver une campagne');
      await type(p,'Code public de l’établissement',institution.slug);await tap(p,'Rechercher les admissions');
      await tap(p,'Commencer la candidature');await type(p,'Nom *','RETRAIT FICTIF');await type(p,'Prénom(s) et postnom *','Recette');
      const draft=await requestAfter(p,'POST','/v1/admissions/applications',()=>tap(p,'Enregistrer'),201);
      const retired=await confirmWrite(p,'Retirer ma candidature','POST','/v1/admissions/applications/'+draft.id+'/withdraw');
      expect(retired.state).toBe('withdrawn');await see(p,'Retiré');
      await shot(p,'13-retrait');
    } finally {await withdrawalSession.context.close();}
    await goto(staff,'/campus/admissions/'+i+'/campaign/'+campaign.id,true);
    await confirmWrite(staff,'Clôturer la campagne','POST',catalog+'/'+campaign.id+'/close');
    await confirmWrite(staff,'Archiver la campagne','POST',catalog+'/'+campaign.id+'/archive');await see(staff,'Archivé');
    note('verified-final-state',{matricule:student.matricule,registrations:enrolled.registrations.length});
    expect(journal.filter(n=>n.step==='browser-error')).toEqual([]);
  } finally {await staffSession.context.close();await candidateSession.context.close();}
});
