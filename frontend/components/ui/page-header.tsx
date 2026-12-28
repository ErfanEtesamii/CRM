import type { ReactNode } from "react";
import { PageHead } from "./page-head";

export function PageHeader(props: { title: ReactNode; description?: ReactNode; actions?: ReactNode; tabs?: ReactNode; className?: string }) {
  return <PageHead {...props} />;
}
