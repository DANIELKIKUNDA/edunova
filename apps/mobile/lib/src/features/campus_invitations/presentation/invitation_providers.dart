import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../university_pedagogy/application/teaching_ports.dart';
import '../application/invitation_ports.dart';
import '../infrastructure/api_invitations.dart';
import '../infrastructure/waiting_code_store.dart';

final _api = Provider<ApiInvitations>((ref) => ApiInvitations(
    ref.watch(apiClientProvider), ref.watch(identityRepositoryProvider)));
final invitationReadProvider =
    Provider<InvitationReadPort>((ref) => ref.watch(_api));
final invitationCommandProvider =
    Provider<InvitationCommandPort>((ref) => ref.watch(_api));
final waitingCodeProvider =
    Provider<WaitingCode>((ref) => const WaitingCodeStore());

/// The invitation someone opened before signing in, if any.
final waitingInvitationProvider = FutureProvider.autoDispose<String?>(
    (ref) => ref.watch(waitingCodeProvider).read());

String invitationError(Object error) =>
    switch (error is TeachingFailure ? error.code : '') {
      'campus_invitation_not_found' =>
        'Ce code n’existe pas ou a été remplacé. Demandez-en un nouveau.',
      'campus_invitation_expired' =>
        'Ce code n’est plus valable. Demandez-en un nouveau.',
      'campus_invitation_closed' =>
        'Cette invitation a déjà servi ou a été annulée.',
      'campus_invitation_for_someone_else' =>
        'Cette invitation est pour une autre personne.',
      'campus_member_already_active' =>
        'Vous êtes déjà membre de cet établissement.',
      'campus_invitation_invalid_contact' =>
        'Une adresse ou un numéro n’est pas correct. Personne n’a été invité.',
      'campus_invitation_invalid_count' =>
        'Invitez au plus 200 personnes à la fois.',
      'too_many' => 'Trop d’essais. Réessayez dans quelques minutes.',
      'forbidden' => 'Cette action ne vous est pas autorisée.',
      'conflict' => 'La situation a changé. Actualisez avant de continuer.',
      'network' => 'Connexion indisponible. Réessayez.',
      _ => 'Opération refusée. Vérifiez les informations.',
    };
