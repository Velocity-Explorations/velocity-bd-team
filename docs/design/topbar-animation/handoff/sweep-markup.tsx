// dashboard/components/Shell.tsx
// Shows where the Sweep layer goes: first child of the bar's root element.

export function SweepLayer() {
  return (
    <div className="topbar-fx" aria-hidden="true">
      <div className="topbar-sweep" />
    </div>
  );
}

// In Shell:
//   <header className="topbar">
//     <SweepLayer />
//     ...existing bar markup
//   </header>
