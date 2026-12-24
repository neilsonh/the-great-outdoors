export function CloseButton({ onClose, floating = false }: { onClose: () => void; floating?: boolean }) {
  return (
    <button
      onClick={onClose}
      aria-label="Close"
      className={`press grid size-9 place-items-center rounded-full ${floating ? "absolute right-3 top-3 z-10 bg-surface/85 text-ink hover:bg-surface" : "-mr-2 -mt-2 text-ink-faint hover:bg-raised hover:text-ink"}`}
    >
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
        <path d="M2 2l10 10M12 2L2 12" />
      </svg>
    </button>
  );
}
