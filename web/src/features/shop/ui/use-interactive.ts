import { useSyncExternalStore } from "react";

// The HTML is readable before hydration. Native controls must not suggest a
// choice has been recorded until React can actually handle the selection.
const subscribe = () => () => undefined;
const interactive = () => true;
const preview = () => false;

export function useInteractive() {
  return useSyncExternalStore(subscribe, interactive, preview);
}
