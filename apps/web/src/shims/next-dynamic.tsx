import { lazy, Suspense, type ComponentType } from "react";
type Loader = () => Promise<{ default: ComponentType<Record<string, unknown>> }>;
export default function dynamic(loader: Loader, options?: { loading?: () => React.ReactNode }) {
  const Loaded = lazy(loader);
  return function DynamicComponent(props: Record<string, unknown>) {
    return <Suspense fallback={options?.loading?.() ?? null}><Loaded {...props} /></Suspense>;
  };
}
