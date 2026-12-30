"use client";
// Full-screen splash (logo + bars) on the first load and on every move to another page. It stays at least MIN_MS so it
// never just flickers, then leaves as soon as the page's first data has arrived (MAX_MS at the latest).
import { useEffect, useState } from "react";
import { useIsFetching } from "@tanstack/react-query";

const MIN_MS = 700;
const MAX_MS = 4000;

export default function PageLoader({ path }: { path: string }) {
  const [waited, setWaited] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const pending = useIsFetching({ predicate: (q) => q.state.status === "pending" });

  useEffect(() => {
    setWaited(null);
    setDone(null);
    const min = setTimeout(() => setWaited(path), MIN_MS);
    const max = setTimeout(() => setDone(path), MAX_MS);
    return () => { clearTimeout(min); clearTimeout(max); };
  }, [path]);
  useEffect(() => { if (waited === path && pending === 0) setDone(path); }, [waited, pending, path]);

  if (done === path) return null;
  return (
    <div className="page-loader" role="status" aria-label="در حال بارگذاری">
      <span className="page-loader-logo" aria-hidden />
      <span className="page-loader-bars" aria-hidden>{[0, 1, 2, 3, 4].map((i) => <i key={i} />)}</span>
    </div>
  );
}
