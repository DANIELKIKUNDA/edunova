import 'dart:convert';
import 'package:edunova_admin/src/features/editorial/content_factory_page.dart';
import 'package:edunova_admin/src/features/editorial/editorial_api.dart';
import 'package:edunova_admin/src/features/editorial/ingestion_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

http.Response response(Object data,[int status=200])=>http.Response(jsonEncode(data),status,headers:{'content-type':'application/json; charset=utf-8'});
void desktop(WidgetTester tester){
  tester.view.devicePixelRatio=1;
  tester.view.physicalSize=const Size(1600,1200);
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}
const runId='run-evidence-123';
const preparedRun={'id':runId,'state':'ready_for_review','quality_score':90,'pipeline_version':'prepared-v1'};
const failedRun={'id':runId,'state':'failed','pipeline_version':'content-factory-ai-v1','attempt':1,'max_attempts':3,'last_error':'factory_ai_provider_failed'};
Map<String,dynamic> detail(Map<String,dynamic> run)=> {
  // Actual API returns a nested run object, not a flat mock.
  'run':run,
  'assets':[{'id':'asset-1','kind':'summary','title':'Source-backed summary','payload_json':'{"text":"Generated text"}','confidence':.9}],
  'evidence':[{'asset_id':'asset-1','page_start':2,'page_end':3,'quote':'Exact source excerpt'}],
  'quality_gates':<dynamic>[],
};
Future<void> openRun(WidgetTester tester)async{
  await tester.pumpWidget(MaterialApp(key:UniqueKey(),home:Scaffold(body:ContentFactoryPage(api:EditorialApi('http://unused.invalid')))));
  await tester.pumpAndSettle();
  await tester.tap(find.textContaining('Run ').first);
  await tester.pumpAndSettle();
}

void main(){
  testWidgets('real nested detail shows source evidence and confirmation before publication',(tester)async{
    desktop(tester);
    var detailRequests=0,releaseRequests=0;
    final client=MockClient((request)async{
      if(request.url.path=='/v1/editorial/me')return response({'role':'owner','active':true});
      if(request.url.path=='/v1/content-factory/runs')return response([preparedRun]);
      if(request.url.path=='/v1/content-factory/runs/$runId/release'){
        expect(request.method,'POST');
        releaseRequests++;
        return response({'summaries':1,'flashcards':0,'questions':0,'exercises':0});
      }
      expect(request.url.path,'/v1/content-factory/runs/$runId');
      detailRequests++;
      return response(detail(preparedRun));
    });
    addTearDown(client.close);
    await http.runWithClient(()async{
      await openRun(tester);
      expect(detailRequests,1);
      expect(find.text('Dossier run-evid'),findsOneWidget);
      expect(find.textContaining('Un bon score technique'),findsOneWidget);
      await tester.tap(find.text('Source-backed summary'));
      await tester.pumpAndSettle();
      expect(find.text('Preuve source · p. 2–3'),findsOneWidget);
      expect(find.byWidgetPredicate((w)=>w is SelectableText&&w.data=='Exact source excerpt'),findsOneWidget);
      expect(releaseRequests,0);
      await tester.tap(find.text('Publier aux étudiants'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Avez-vous relu les supports'),findsOneWidget);
      await tester.tap(find.text('Annuler'));
      await tester.pumpAndSettle();
      expect(releaseRequests,0);
      await tester.tap(find.text('Publier aux étudiants'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton,'Confirmer la publication'));
      await tester.pumpAndSettle();
      expect(releaseRequests,1);
      expect(find.textContaining('Publié : 1'),findsOneWidget);
      expect(tester.takeException(),isNull);
    },()=>client);
  });

  testWidgets('failed generation gives a French reason and never automatically retries',(tester)async{
    desktop(tester);
    var processRequests=0;
    final client=MockClient((request)async{
      if(request.url.path=='/v1/editorial/me')return response({'role':'editor','active':true});
      if(request.url.path=='/v1/content-factory/runs')return response([failedRun]);
      if(request.url.path=='/v1/content-factory/runs/$runId/process'){
        expect(request.method,'POST');
        processRequests++;
        return response({'detail':'factory_ai_daily_budget_exhausted'},422);
      }
      expect(request.url.path,'/v1/content-factory/runs/$runId');
      return response(detail(failedRun));
    });
    addTearDown(client.close);
    await http.runWithClient(()async{
      await openRun(tester);
      expect(find.textContaining('Le fournisseur IA n’a pas répondu'),findsOneWidget);
      expect(find.text('factory_ai_provider_failed'),findsNothing);
      expect(processRequests,0);
      await tester.tap(find.text('Relancer manuellement'));
      await tester.pumpAndSettle();
      expect(find.textContaining('peut utiliser des crédits IA'),findsOneWidget);
      await tester.tap(find.text('Annuler'));
      await tester.pumpAndSettle();
      expect(processRequests,0);
      await tester.tap(find.text('Relancer manuellement'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton,'Confirmer le traitement'));
      await tester.pumpAndSettle();
      expect(processRequests,1);
      expect(find.textContaining('Budget IA journalier atteint'),findsOneWidget);
      expect(tester.widget<OutlinedButton>(find.widgetWithText(OutlinedButton,'Relancer manuellement')).onPressed,isNull);
      expect(find.text('Publier aux étudiants'),findsNothing);
      expect(tester.takeException(),isNull);
    },()=>client);
  });

  testWidgets('reviewer has no write actions',(tester)async{
    desktop(tester);
    for(final run in [preparedRun,failedRun]){
      final client=MockClient((request)async{
        expect(request.method,'GET');
        if(request.url.path=='/v1/editorial/me')return response({'role':'reviewer','active':true});
        if(request.url.path=='/v1/content-factory/runs')return response([run]);
        expect(request.url.path,'/v1/content-factory/runs/$runId');
        return response(detail(run));
      });
      await http.runWithClient(()async{
        await openRun(tester);
        expect(find.text('Publier aux étudiants'),findsNothing);
        expect(find.text('Relancer manuellement'),findsNothing);
      },()=>client);
      client.close();
    }
    expect(tester.takeException(),isNull);
  });

  for(final medical in [false,true]){
    testWidgets('ingested document requires explicit generation confirmation (medical=$medical)',(tester)async{
      desktop(tester);
      var creates=0;
      final client=MockClient((request)async{
        if(request.url.path=='/v1/content-factory/runs'){
          expect(request.method,'POST');
          expect(jsonDecode(request.body),{
            'document_id':'doc',
            if(medical)'remote_medical_consent':{
              'academic_only':true,'no_patient_or_personal_data':true,'no_individual_clinical_advice':true,'rights_and_transfer_authorized':true,'qualified_review_confirmed':true,
            },
          });
          creates++;
          return medical?response({'detail':'factory_ai_medical_opt_in_required'},422):response({'id':runId,'state':'queued'});
        }
        expect(request.method,'GET');
        expect(request.url.path,'/v1/ingestion/batches/batch');
        return response({
          'batch':{'id':'batch','name':'Bio','state':'completed','defaults':{'risk':medical?'medical':'standard'}},
          'metrics':{'total_documents':1,'succeeded':1,'dead_letter':0,'rejected':0},
          'documents':[{'id':'doc','filename':'source.pdf','state':'succeeded'}],
          'jobs':<dynamic>[], 'results':<dynamic>[],
        });
      });
      addTearDown(client.close);
      await http.runWithClient(()async{
        await tester.pumpWidget(MaterialApp(home:IngestionBatchPage(api:EditorialApi('http://unused.invalid'),batchId:'batch',canEdit:true)));
        await tester.pumpAndSettle();
        expect(find.textContaining('sans appel IA'),findsOneWidget);
        await tester.tap(find.byTooltip('Préparer les supports du cours'));
        await tester.pumpAndSettle();
        expect(find.textContaining('des crédits utilisés'),findsOneWidget);
        if(medical){
          expect(find.textContaining('désactivé par défaut'),findsOneWidget);
          expect(tester.widget<CheckboxListTile>(find.byType(CheckboxListTile)).value,isFalse);
          expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton,'Créer le dossier')).onPressed,isNull);
        }
        await tester.tap(find.text('Annuler'));
        await tester.pumpAndSettle();
        expect(creates,0);
        await tester.tap(find.byTooltip('Préparer les supports du cours'));
        await tester.pumpAndSettle();
        if(medical){
          expect(tester.widget<CheckboxListTile>(find.byType(CheckboxListTile)).value,isFalse);
          await tester.tap(find.byType(CheckboxListTile));
          await tester.pumpAndSettle();
        }
        await tester.tap(find.widgetWithText(FilledButton,'Créer le dossier'));
        await tester.pumpAndSettle();
        expect(creates,1);
        expect(find.textContaining(medical?'Le transfert distant des cours médicaux est désactivé':'Dossier enregistré'),findsOneWidget);
        expect(tester.takeException(),isNull);
      },()=>client);
    });
  }

  testWidgets('remote medical course remains a draft even for owner',(tester)async{
    desktop(tester);
    final run={...preparedRun,'pipeline_version':'content-factory-ai-v1','academic_context_json':jsonEncode({'risk':'medical','remote_medical_consent':{'academic_only':true}})};
    final client=MockClient((request)async{
      expect(request.method,'GET');
      if(request.url.path=='/v1/editorial/me')return response({'role':'owner','active':true});
      if(request.url.path=='/v1/content-factory/runs')return response([run]);
      expect(request.url.path,'/v1/content-factory/runs/$runId');
      return response(detail(run));
    });
    addTearDown(client.close);
    await http.runWithClient(()async{
      await openRun(tester);
      expect(find.textContaining('Brouillon médical IA'),findsOneWidget);
      expect(find.text('Publier aux étudiants'),findsNothing);
      expect(tester.takeException(),isNull);
    },()=>client);
  });
}
