"use client";

import { useEffect } from "react";

/** Arriving at a step with #review-{gate} (a gate row in the step list, WV8) opens that gate's review on the card and
 *  brings it into view, as it does when the address's hash changes. Health passes no prefix, so #runs and #judges open
 *  their folds (sitewide v2, AV3). */
export function ReviewHash({ prefix = "review-" }: { prefix?: string }) {
  useEffect(() => {
    const show = () => {
      const id = decodeURIComponent(window.location.hash.slice(1));
      if (!id || !id.startsWith(prefix)) return;
      const review = document.getElementById(id);
      if (review instanceof HTMLDetailsElement) {
        review.open = true;
        review.scrollIntoView({ block: "start" });
      }
    };
    show();
    window.addEventListener("hashchange", show);
    return () => window.removeEventListener("hashchange", show);
  }, [prefix]);
  return null;
}
