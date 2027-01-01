import 'package:edunova_admin/src/features/editorial/editorial_api.dart';
import 'package:edunova_admin/src/features/editorial/factory_messages.dart';
import 'package:flutter_test/flutter_test.dart';

void main(){
  test('stable French messages omit raw provider details',(){
    const codes={
      'factory_ai_daily_budget_exhausted':'Budget IA journalier',
      'factory_ai_budget_unavailable':'contrôle du budget',
      'factory_ai_provider_failed':'fournisseur IA',
      'factory_ai_call_limit_exceeded':'chapitres plus courts',
      'factory_ai_prompt_too_large':'Divisez-le',
      'factory_ai_invalid_response':'pas exploitable',
      'factory_ai_source_not_authorized':'droits',
      'factory_ai_unavailable':'pas disponible',
      'factory_ai_source_changed':'Réimportez',
      'factory_ai_result_unavailable':'Actualisez',
      'factory_ai_lease_lost':'Actualisez',
      'factory_ai_medical_opt_in_required':'désactivé',
      'factory_ai_medical_consent_required':'déclarations',
      'factory_ai_medical_source_review_required':'validation éditoriale',
      'factory_ai_medical_review_changed':'relecture qualifiée',
      'factory_ai_medical_draft_only':'brouillon',
    };
    for(final entry in codes.entries){
      final message=factoryCodeMessage(entry.key);
      expect(message,contains(entry.value));
      expect(message,isNot(contains(entry.key)));
    }
    expect(factoryErrorMessage(const StudioApiException(403,'secret-abc')),contains('rôle'));
    expect(factoryCodeMessage('secret-abc'),isNot(contains('secret-abc')));
    expect(factoryCodeMessage('prepared_material_refused: questions 3, exercises 1'),contains('QCM n° 3, exercice n° 1'));
    expect(factoryCodeMessage('prepared_material_refused: secret-abc'),isNot(contains('secret-abc')));
  });
  test('permanent or exhausted runs cannot be retried blindly',(){
    expect(canRetryFactoryRun({'state':'queued'}),isTrue);
    expect(canRetryFactoryRun({'state':'failed','attempt':1,'max_attempts':3,'last_error':'factory_ai_provider_failed'}),isTrue);
    expect(canRetryFactoryRun({'state':'failed','attempt':3,'max_attempts':3,'last_error':'factory_ai_provider_failed'}),isFalse);
    for(final code in ['factory_ai_source_not_authorized','factory_ai_source_changed','factory_ai_prompt_too_large','factory_ai_call_limit_exceeded','quality_gate_blocked']){
      expect(canRetryFactoryRun({'state':'failed','attempt':1,'max_attempts':3,'last_error':code}),isFalse);
    }
    expect(canRetryFactoryRun({'state':'ready_for_review'}),isFalse);
  });
}
