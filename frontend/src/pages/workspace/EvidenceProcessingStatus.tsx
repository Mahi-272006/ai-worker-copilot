import type { EvidenceOut, EvidenceProcessingEligibility } from '../../backendTypes';

const descriptions = {
  pending: 'Waiting for processing.',
  processing: 'Processing has not finished.',
  processed: 'Processing completed. Validation is a separate step.',
  failed: 'Processing failed.',
};
const actions = { process: 'Process evidence', retry: 'Retry processing', recover: 'Recover processing' };
const labels = { pending: 'Pending', processing: 'Processing', processed: 'Processed', failed: 'Failed' };
const safeErrors: Record<string, string> = {
  'Stored evidence file is missing.': 'The stored file could not be found.',
  'Invalid evidence storage path.': 'The stored file is unavailable.',
  'The expected component is unavailable.': 'The checklist information is unavailable.',
  'Evidence processing failed unexpectedly.': 'Processing stopped unexpectedly.',
};

function failureExplanation(flags: Record<string, unknown> | null) {
  if (!flags) return null;
  const error = flags.processing_error;
  if (typeof error === 'string' && safeErrors[error]) return safeErrors[error];
  const audio = flags.audio_quality;
  if (audio && typeof audio === 'object' && 'usable' in audio && audio.usable === false) {
    return 'The recording could not be used. Check the audio or upload a replacement.';
  }
  if (flags.ocr_status && flags.ocr_status !== 'success') {
    return 'The document could not be read. Check the file or upload a replacement.';
  }
  return null;
}

export default function EvidenceProcessingStatus({ record, eligibility, busy, editable, onAction }: {
  record: EvidenceOut;
  eligibility?: EvidenceProcessingEligibility;
  busy: boolean;
  editable: boolean;
  onAction: () => void;
}) {
  const status = record.processing_status;
  const error = failureExplanation(record.quality_flags);
  const canAct = editable && record.lifecycle_status !== 'superseded' && status !== 'processed';
  const expected = { pending: 'process', failed: 'retry', processing: 'recover' } as const;
  const action = status !== 'processed' && eligibility?.action === expected[status] ? eligibility.action : null;
  return <div className="space-y-1">
    <p>Processing: {labels[status]}</p>
    <p>{descriptions[status]}</p>
    {status === 'failed' && error && <p className="text-amber-800">{error}</p>}
    {canAct && action && <button type="button" className="btn-secondary" disabled={busy} onClick={onAction}>
      {actions[action]}
    </button>}
    {canAct && !action && (status !== 'pending' || eligibility?.reason) && <p className="text-muted">
      {eligibility?.reason ?? (status === 'processing' ? 'Evidence recovery is not available yet.' : 'Retry availability is being checked.')}
    </p>}
  </div>;
}
