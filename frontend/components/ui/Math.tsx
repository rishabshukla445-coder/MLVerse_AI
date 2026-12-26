import katex from "katex";
import "katex/dist/katex.min.css";

/** Renders a LaTeX string. Input comes from our own lesson files, not from users. */
export function Math({ latex, block = false }: { latex: string; block?: boolean }) {
  const html = katex.renderToString(latex, { displayMode: block, throwOnError: false });
  return (
    <span
      className={block ? "block overflow-x-auto py-2" : undefined}
      role="math"
      aria-label={latex}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}