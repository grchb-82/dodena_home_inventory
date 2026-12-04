/* Copy reference values without sending them to any external service. */
export function copyButton(panel, button) {
  if (button.dataset.copy === undefined) return false;
  const value = button.dataset.copy;
  const fallback = () => {
    const area = document.createElement('textarea');
    area.value = value;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.append(area);
    area.select();
    let copied = false;
    try { copied = document.execCommand('copy'); } catch (_) { /* manual copy remains possible */ }
    finally { area.remove(); }
    return copied;
  };
  const result = success => {
    button.textContent = success ? 'Kopiert' : 'Bitte manuell kopieren';
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(value).then(() => result(true), () => result(fallback()));
  } else {
    result(fallback());
  }
  return true;
}
