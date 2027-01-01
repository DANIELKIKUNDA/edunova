/// Someone invited by e-mail or phone, who has not answered yet.
class PendingInvitation {
  const PendingInvitation(
      {required this.id,
      required this.contact,
      required this.role,
      required this.expiresAt,
      required this.version,
      this.unitId,
      this.expired = false});
  final String id, contact, role;
  final String? unitId;
  final DateTime expiresAt;
  final int version;
  final bool expired;
}

/// An invitation just sent: the only moment its code is known.
class SentInvitation {
  const SentInvitation(this.invitation, this.code);
  final PendingInvitation invitation;
  final String code;

  /// Easier to read aloud and to type: ABCD-EFGH-JKLM.
  String get readableCode => [
        for (var i = 0; i < code.length; i += 4)
          code.substring(i, i + 4 > code.length ? code.length : i + 4)
      ].join('-');
}

/// What the person holding a code sees before joining.
class InvitationPreview {
  const InvitationPreview(
      {required this.institution,
      required this.role,
      required this.contact,
      required this.forMe});
  final String institution, role, contact;
  final bool forMe;
}

class InvitationUnit {
  const InvitationUnit(this.id, this.name);
  final String id, name;
}

class InvitationBoard {
  const InvitationBoard(this.pending, this.units);
  final List<PendingInvitation> pending;
  final List<InvitationUnit> units;
  String? unitName(String? id) {
    for (final unit in units) {
      if (unit.id == id) return unit.name;
    }
    return null;
  }
}

/// The people typed or pasted, one per line or separated by commas.
class TypedContacts {
  const TypedContacts._(this.valid, this.wrong);
  final List<String> valid, wrong;

  factory TypedContacts.read(String text) {
    final valid = <String>{}, wrong = <String>{};
    for (final part in text.split(RegExp(r'[\n,;]+'))) {
      final one = part.trim();
      if (one.isEmpty) continue;
      final looksRight = one.contains('@')
          ? RegExp(r'^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$').hasMatch(one)
          : RegExp(r'^(\+|00?)\d{8,15}$')
              .hasMatch(one.replaceAll(RegExp(r'[\s().\-]'), ''));
      (looksRight ? valid : wrong).add(one);
    }
    return TypedContacts._(valid.toList(), wrong.toList());
  }
}

/// The message the person who invites sends the way they already talk.
String invitationMessage(
    SentInvitation sent, String institution, String role, String link) {
  final until = sent.invitation.expiresAt.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return [
    'Bonjour, $institution vous invite sur EduNova (fonction : $role).',
    link.isEmpty
        ? 'Dans EduNova, ouvrez « J’ai un code d’invitation ».'
        : 'Ouvrez ce lien : $link',
    'Créez votre compte ou connectez-vous avec ${sent.invitation.contact}.',
    'Code : ${sent.readableCode}',
    'Valable jusqu’au ${two(until.day)}/${two(until.month)}/${until.year}.',
  ].join('\n');
}

/// Where a message can be sent: the person's number when it is known.
List<({String label, Uri uri})> invitationChannels(
    String contact, String message) {
  // Encoded by hand: a mail program would show « + » instead of spaces.
  final text = Uri.encodeComponent(message);
  if (contact.contains('@')) {
    return [
      (
        label: 'E-mail',
        uri: Uri.parse(
            'mailto:$contact?subject=${Uri.encodeComponent('Invitation EduNova')}&body=$text')
      ),
      (label: 'WhatsApp', uri: Uri.parse('https://wa.me/?text=$text')),
    ];
  }
  final digits = contact.replaceAll(RegExp(r'\D'), '');
  return [
    (label: 'WhatsApp', uri: Uri.parse('https://wa.me/$digits?text=$text')),
    (label: 'SMS', uri: Uri.parse('sms:$contact?body=$text')),
  ];
}
