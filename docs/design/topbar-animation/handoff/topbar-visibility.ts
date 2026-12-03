// dashboard/components/topbar-visibility.ts
// Sets data-tab-hidden on <html> while the tab is hidden, so decorative
// bar animations can pause. Call once from Shell:
//   useEffect(() => watchTabVisibility(), []);

export function watchTabVisibility() {
  const set = () =>
    document.documentElement.toggleAttribute('data-tab-hidden', document.hidden);
  set();
  document.addEventListener('visibilitychange', set);
  return () => document.removeEventListener('visibilitychange', set);
}
