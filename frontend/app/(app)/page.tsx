"use client";
// Home: the first page after login. The artwork fills the screen beside the side panel, with no overlay text.
export default function Home() {
  return (
    <picture>
      <source media="(max-aspect-ratio: 1/1)" srcSet="/welcome/welcome-9x16.webp" />
      <source media="(max-aspect-ratio: 3/2)" srcSet="/welcome/welcome-4x3.webp" />
      <source media="(min-aspect-ratio: 2/1)" srcSet="/welcome/welcome-21x9.webp" />
      <img src="/welcome/welcome-16x9.webp" alt="" fetchPriority="high" className="pointer-events-none fixed inset-0 -z-10 h-full w-full object-cover object-left-bottom" />
    </picture>
  );
}
