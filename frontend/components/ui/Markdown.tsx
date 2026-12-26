"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import "katex/dist/katex.min.css";

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };
  return (
    <div className="my-3 overflow-hidden rounded-lg border border-line bg-bg">
      <div className="flex items-center justify-between border-b border-line px-3 py-1.5 text-xs text-muted">
        <span>{lang || "code"}</span>
        <button type="button" onClick={copy} className="hover:text-fg">
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 text-xs leading-relaxed">
        <code>{code}</code>
      </pre>
    </div>
  );
}

/** Renders model output as Markdown (headings, lists, tables, code, LaTeX). Raw HTML is not allowed. */
export function Markdown({ children }: { children: string }) {
  return (
    <div className="text-sm leading-relaxed [&>*:first-child]:mt-0 [&>*:last-child]:mb-0">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { throwOnError: false }]]}
        components={{
          h1: (p) => <h3 className="mb-2 mt-4 text-base font-semibold text-fg" {...p} />,
          h2: (p) => <h3 className="mb-2 mt-4 text-base font-semibold text-fg" {...p} />,
          h3: (p) => <h4 className="mb-1.5 mt-3 text-sm font-semibold text-fg" {...p} />,
          h4: (p) => <h4 className="mb-1.5 mt-3 text-sm font-semibold text-fg" {...p} />,
          p: (p) => <p className="my-2" {...p} />,
          ul: (p) => <ul className="my-2 list-disc space-y-1 pl-5 marker:text-accent" {...p} />,
          ol: (p) => <ol className="my-2 list-decimal space-y-1 pl-5 marker:text-accent" {...p} />,
          li: (p) => <li className="pl-0.5" {...p} />,
          strong: (p) => <strong className="font-semibold text-fg" {...p} />,
          a: (p) => <a className="text-accent underline underline-offset-2" target="_blank" rel="noopener noreferrer" {...p} />,
          hr: () => <hr className="my-4 border-line" />,
          blockquote: (p) => <blockquote className="my-3 border-l-2 border-accent pl-3 text-muted" {...p} />,
          table: (p) => (
            <div className="my-3 overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-left text-xs" {...p} />
            </div>
          ),
          th: (p) => <th className="border-b border-line bg-surface-2 px-3 py-2 font-medium" {...p} />,
          td: (p) => <td className="border-b border-line/50 px-3 py-2" {...p} />,
          pre: ({ children }) => <>{children}</>,
          code: ({ className, children }) => {
            const text = String(children).replace(/\n$/, "");
            const lang = /language-(\w+)/.exec(className ?? "")?.[1];
            if (lang || text.includes("\n")) return <CodeBlock lang={lang ?? ""} code={text} />;
            return <code className="rounded bg-bg px-1.5 py-0.5 font-mono text-[0.85em] text-accent">{children}</code>;
          },
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}