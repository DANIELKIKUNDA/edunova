import 'dart:convert';
import 'editorial_api.dart';

/// Translate only stable public codes; never display raw provider responses.
String factoryErrorMessage(Object error) {
  if (error is StudioApiException) {
    if (error.statusCode == 401) return 'Session expirée. Reconnectez-vous avant de continuer.';
    if (error.statusCode == 403) return 'Votre rôle ne permet pas cette action. Contactez le responsable éditorial.';
    return factoryCodeMessage(error.code);
  }
  return 'Connexion ou résultat indisponible. Actualisez le dossier avant toute relance.';
}
String factoryCodeMessage(String code) {
  if (code.startsWith('prepared_material_refused:')) {
    const labels = {'points':'résumé','flashcards':'carte','questions':'QCM','exercises':'exercice','complements':'complément'};
    final parsed=<String>[];
    for(final part in code.substring('prepared_material_refused:'.length).split(',')){
      final match=RegExp(r'^(points|flashcards|questions|exercises|complements) ([1-9][0-9]{0,3})$').firstMatch(part.trim());
      if(match!=null)parsed.add('${labels[match.group(1)]} n° ${match.group(2)}');
    }
    return parsed.isEmpty?'Fichier refusé. Corrigez les citations ou éléments non conformes, puis importez à nouveau.':'Fichier refusé : ${parsed.join(', ')}. Corrigez ces éléments puis importez à nouveau.';
  }
  return switch(code){
    'factory_ai_daily_budget_exhausted'=>'Budget IA journalier atteint. Attendez son renouvellement ou importez des supports préparés.',
    'factory_ai_budget_unavailable'=>'Le contrôle du budget IA est indisponible. Demandez au responsable de le rétablir avant toute relance.',
    'factory_ai_provider_failed'=>'Le fournisseur IA n’a pas répondu correctement. Vérifiez son état avec le responsable avant de relancer.',
    'factory_ai_call_limit_exceeded'=>'Ce document dépasse la limite de génération. Préparez des chapitres plus courts ou importez des supports préparés.',
    'factory_ai_prompt_too_large'=>'Le document dépasse la taille autorisée. Divisez-le en chapitres avant de créer un nouveau dossier.',
    'factory_ai_invalid_response'=>'La réponse IA n’est pas exploitable. Vérifiez le document et relancez manuellement seulement si nécessaire.',
    'factory_ai_source_not_authorized'=>'Cette source ne peut pas être envoyée à l’IA distante. Vérifiez les droits et le niveau de risque, ou utilisez des supports préparés localement.',
    'factory_ai_medical_opt_in_required'=>'Le transfert distant des cours médicaux est désactivé. Utilisez des supports préparés localement.',
    'factory_ai_medical_consent_required'=>'Les déclarations nécessaires au transfert sont incomplètes. Confirmez-les explicitement si elles sont exactes, ou utilisez des supports préparés.',
    'factory_ai_medical_source_review_required'=>'La source médicale doit recevoir une validation éditoriale et de sécurité indépendante avant tout transfert.',
    'factory_ai_medical_review_changed'=>'La validation de la source médicale a changé. Demandez une nouvelle relecture qualifiée.',
    'factory_ai_medical_draft_only'=>'Le résultat médical généré à distance reste un brouillon. Aucune publication directe aux étudiants n’est permise.',
    'factory_ai_unavailable'=>'La génération IA n’est pas disponible. Contactez le responsable ou utilisez des supports préparés.',
    'factory_ai_source_changed'=>'La source a changé depuis la préparation. Réimportez la version correcte avant de créer un nouveau dossier.',
    'factory_ai_result_unavailable'=>'Le résultat n’a pas pu être enregistré ou récupéré. Actualisez le dossier avant toute relance.',
    'factory_ai_lease_lost'=>'Le traitement a perdu sa réservation. Actualisez pour vérifier son état avant toute relance.',
    'factory_run_attempts_exhausted'=>'Le nombre maximal de tentatives est atteint. Demandez au responsable de vérifier ce dossier.',
    'factory_run_not_processable'=>'Ce dossier n’est pas disponible pour un traitement. Actualisez son état.',
    'processed_ingestion_document_required'=>'Le document doit être traité avec succès dans Ingestion avant d’être utilisé.',
    'factory_source_has_no_usable_text'=>'Aucun texte exploitable. Vérifiez le résultat OCR ou importez un document lisible.',
    'factory_source_too_large'=>'Le document est trop volumineux. Divisez-le en chapitres et importez-les séparément.',
    'prepared_material_empty'=>'Le fichier ne contient aucun support exploitable. Ajoutez des résumés, cartes, QCM ou exercices.',
    'quality_gate_blocked'=>'Les contrôles ont bloqué le dossier. Consultez l’onglet Qualité et corrigez les éléments signalés.',
    'study_pack_course_not_published'=>'Publiez d’abord le cours dans « Prêts à publier », après la validation éditoriale.',
    'study_pack_empty'=>'Rien à publier dans ce dossier.',
    'factory_run_not_releasable'=>'Ce dossier n’est pas prêt pour la publication. Terminez sa relecture.',
    _=>'Action impossible. Actualisez le dossier ou demandez au responsable de vérifier le problème.',
  };
}
bool canRetryFactoryRun(Map<String,dynamic> run){
  if(run['state']=='queued')return true;
  final attempt=run['attempt'], max=run['max_attempts'];
  if(run['state']!='failed'||attempt is! int||max is! int||attempt>=max)return false;
  return const {'factory_ai_daily_budget_exhausted','factory_ai_budget_unavailable','factory_ai_provider_failed','factory_ai_invalid_response','factory_ai_unavailable','factory_ai_result_unavailable','factory_ai_lease_lost'}.contains(run['last_error']);
}
Map<String,dynamic> factoryAcademicContext(Map<String,dynamic> run){
  try{
    final raw=run['academic_context_json'];
    final decoded=raw is String?jsonDecode(raw):raw;
    return decoded is Map<String,dynamic>?decoded:<String,dynamic>{};
  }catch(_){return <String,dynamic>{};}
}
bool isMedicalRemoteDraft(Map<String,dynamic> run){
  final context=factoryAcademicContext(run);
  return run['pipeline_version']=='content-factory-ai-v1'&&(context['risk']=='medical'||context['remote_medical_consent']!=null);
}
