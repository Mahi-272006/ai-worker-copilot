import type { EvidenceOut } from '../../backendTypes';

export default function EvidenceLifecycle({ record, records, isActive }: {
  record: EvidenceOut; records: EvidenceOut[]; isActive?: boolean;
}) {
  const original = records.find((r) => r.id === record.replaces_evidence_id);
  const replacement = records.find((r) => r.replaces_evidence_id === record.id && r.replacement_activated_at);
  return <>
    <p className="font-medium">
      {record.lifecycle_status === 'superseded' ? 'Superseded'
        : record.lifecycle_status === 'replacement_pending' ? 'Replacement awaiting acceptance'
          : isActive === false ? 'Additional evidence (not active)' : 'Current evidence'}
    </p>
    {record.replaces_evidence_id && <p className="text-muted">
      Replaces: {original?.original_filename ?? record.replaces_evidence_id}
    </p>}
    {replacement && <p className="text-muted">Replaced by: {replacement.original_filename}</p>}
  </>;
}
