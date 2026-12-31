import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/staff_admission_ports.dart';
import '../domain/staff_admission_models.dart';
import '../domain/admission_models.dart';
import 'staff_admission_common.dart';

class StaffCommitteePage extends ConsumerStatefulWidget {
  const StaffCommitteePage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<StaffCommitteePage> createState() => _CommitteeState();
}

class _CommitteeState
    extends StaffRemoteState<StaffCommitteePage, List<CommitteeCardData>> {
  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability =>
      CampusWorkspaceAction.admissionCommittees;
  @override
  Future<List<CommitteeCardData>> fetch(StaffAdmissionQueries queries) =>
      queries.committees(institution);
  bool get _canCreate =>
      workspace?.permissions?.contains('admissions.committee') ??
      workspace != null &&
      CampusWorkspacePolicy.actions(workspace!)
          .contains(CampusWorkspaceAction.studentRecords);
  Future<void> _create() async {
    final campaigns = await perform((_) => queries.campaigns(institution));
    if (campaigns == null || !mounted) return;
    final campaign = await chooseAdmission(
        context, 'Campagne de la commission', campaigns, (c) => c.title);
    if (campaign == null || !mounted) return;
    final people = await perform((_) =>
        queries.eligibleMembers(institution, campaign.id, committee: true));
    if (people == null || people.isEmpty || !mounted) return;
    final name = TextEditingController(),
        quorum = TextEditingController(text: '1');
    StaffChoice? chair;
    final selected = <String>{};
    final form = GlobalKey<FormState>();
    try {
      final result = await showDialog<bool>(
          context: context,
          builder: (c) => StatefulBuilder(
              builder: (c, update) => AlertDialog(
                      title: const Text('Constituer une commission'),
                      content: SizedBox(
                          width: 500,
                          child: SingleChildScrollView(
                              child: Form(
                                  key: form,
                                  child: Column(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        TextFormField(
                                            controller: name,
                                            decoration: const InputDecoration(
                                                labelText:
                                                    'Nom de la commission'),
                                            validator: (x) =>
                                                x == null || x.trim().isEmpty
                                                    ? 'Nom obligatoire'
                                                    : null),
                                        DropdownButtonFormField<StaffChoice>(
                                            isExpanded: true,
                                            initialValue: chair,
                                            decoration: const InputDecoration(
                                                labelText: 'Président'),
                                            items: [
                                              for (final p in people)
                                                DropdownMenuItem(
                                                    value: p,
                                                    child: Text(p.label,
                                                        overflow: TextOverflow
                                                            .ellipsis))
                                            ],
                                            onChanged: (v) =>
                                                update(() => chair = v),
                                            validator: (v) => v == null
                                                ? 'Président obligatoire'
                                                : null),
                                        const Text('Membres votants'),
                                        for (final p in people)
                                          CheckboxListTile(
                                              value: selected.contains(p.id) ||
                                                  chair?.id == p.id,
                                              title: Text(p.label),
                                              subtitle: Text(p.role),
                                              onChanged: chair?.id == p.id
                                                  ? null
                                                  : (v) => update(() {
                                                        if (v == true) {
                                                          selected.add(p.id);
                                                        } else {
                                                          selected.remove(p.id);
                                                        }
                                                      })),
                                        TextFormField(
                                            controller: quorum,
                                            keyboardType: TextInputType.number,
                                            decoration: const InputDecoration(
                                                labelText: 'Quorum'),
                                            validator: (x) => int.tryParse(
                                                            x ?? '') ==
                                                        null ||
                                                    int.parse(x!) < 1
                                                ? 'Nombre positif obligatoire'
                                                : null),
                                      ])))),
                      actions: [
                        TextButton(
                            onPressed: () => Navigator.pop(c, false),
                            child: const Text('Annuler')),
                        FilledButton(
                            onPressed: () {
                              if (form.currentState?.validate() == true) {
                                Navigator.pop(c, true);
                              }
                            },
                            child: const Text('Créer la commission'))
                      ])));
      if (result == true && mounted && chair != null) {
        await perform((c) => c.createCommittee(
            institution,
            campaign.id,
            name.text.trim(),
            chair!.id,
            selected.toList(),
            int.parse(quorum.text)));
      }
    } finally {
      name.dispose();
      quorum.dispose();
    }
  }

  Future<void> _tally(CommitteeCardData committee, CommitteeCase item) async {
    final tally = await perform(
        (_) => queries.tally(institution, committee.id, item.reviewId));
    if (tally == null || !mounted) return;
    await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
                title: const Text('Résultats des votes'),
                content: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${tally.votes} vote(s) · quorum ${tally.quorum}'),
                      Text(tally.met ? 'Quorum atteint' : 'Quorum non atteint'),
                      for (final count in tally.counts.entries)
                        Text('${_recommendation(count.key)} : ${count.value}'),
                    ]),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('Fermer'))
                ]));
  }

  Future<void> _vote(CommitteeCardData committee, CommitteeCase item) async {
    final recommendation = await chooseAdmission(
        context,
        'Recommandation du membre',
        const ['admit', 'refuse', 'waitlist', 'abstain'],
        _recommendation);
    if (recommendation == null || !mounted) return;
    final note = await askAdmissionReason(context, 'Note du membre',
        label: 'Note facultative', optional: true);
    if (note != null && mounted) {
      await perform((c) => c.vote(institution, committee.id, item.reviewId,
          recommendation, note.isEmpty ? null : note));
    }
  }

  @override
  Widget build(BuildContext context) => screen(
          'Commissions d’admission',
          Icons.groups_outlined,
          'Commissions et votes consultables uniquement par les responsables et membres habilités. Un vote ne constitue pas une admission.',
          [
            if (_canCreate)
              FilledButton.icon(
                  onPressed: _create,
                  icon: const Icon(Icons.group_add_outlined),
                  label: const Text('Nouvelle commission')),
            if (data?.isEmpty ?? true)
              admissionEmpty(
                  'Aucune commission accessible',
                  'Les commissions auxquelles vous participez apparaîtront ici.',
                  Icons.groups_outlined),
            for (final committee in data ?? <CommitteeCardData>[])
              Card(
                  child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            ListTile(
                                contentPadding: EdgeInsets.zero,
                                leading: const Icon(Icons.groups_outlined),
                                title: Text(committee.name),
                                subtitle: Text(
                                    '${committee.campaignTitle} · Quorum ${committee.quorum}')),
                            for (final item in committee.cases)
                              Card(
                                  child: Padding(
                                      padding: const EdgeInsets.all(10),
                                      child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            ListTile(
                                                contentPadding: EdgeInsets.zero,
                                                leading: const Icon(Icons
                                                    .assignment_ind_outlined),
                                                title: Text(item.name),
                                                subtitle: Text(admissionStatus(
                                                    item.state))),
                                            Wrap(spacing: 6, children: [
                                              if (committee.canVote &&
                                                  const {
                                                    'complete',
                                                    'eligible',
                                                    'waitlisted'
                                                  }.contains(item.state))
                                                OutlinedButton.icon(
                                                    onPressed: () =>
                                                        _vote(committee, item),
                                                    icon: const Icon(Icons
                                                        .how_to_vote_outlined),
                                                    label: const Text('Voter')),
                                              TextButton.icon(
                                                  onPressed: () =>
                                                      _tally(committee, item),
                                                  icon: const Icon(
                                                      Icons.poll_outlined),
                                                  label:
                                                      const Text('Résultats')),
                                            ])
                                          ])))
                          ])))
          ]);
}

String _recommendation(String v) => switch (v) {
      'admit' => 'Admettre',
      'refuse' => 'Refuser',
      'waitlist' => 'Liste d’attente',
      'abstain' => 'Abstention',
      _ => 'Recommandation'
    };
