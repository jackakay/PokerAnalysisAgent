export function ComingSoon({ title }: { title: string }) {
  return (
    <div className="mx-auto w-full max-w-3xl px-4 pt-16 sm:px-6">
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-2 text-mist-dim">This page hasn&apos;t been built yet.</p>
    </div>
  );
}
