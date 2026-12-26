"use client";

import { useState } from "react";
import { recordQuiz } from "@/lib/progress";
import { Button } from "@/components/ui/primitives";
import type { QuizQuestion } from "@/types/api";

export function Quiz({ slug, questions, onFinish }: { slug: string; questions: QuizQuestion[]; onFinish?: (score: number) => void }) {
  const [picked, setPicked] = useState<(number | null)[]>(() => questions.map(() => null));
  const [checked, setChecked] = useState(false);
  const score = picked.reduce<number>((s, p, i) => s + (p === questions[i].answer ? 1 : 0), 0);
  const allAnswered = picked.every((p) => p !== null);

  const check = () => {
    setChecked(true);
    recordQuiz(slug, score, questions.length);
    onFinish?.(score);
  };
  const retry = () => { setPicked(questions.map(() => null)); setChecked(false); };

  return (
    <div className="space-y-5">
      {questions.map((q, qi) => (
        <fieldset key={qi} className="rounded-lg border border-line bg-surface-2 p-4">
          <legend className="px-1 text-sm font-medium">{qi + 1}. {q.q}</legend>
          <div className="mt-2 space-y-1.5">
            {q.options.map((o, oi) => {
              const isAnswer = oi === q.answer;
              const isPicked = picked[qi] === oi;
              const state = checked ? (isAnswer ? "border-ok bg-ok/10" : isPicked ? "border-danger bg-danger/10" : "border-line") : isPicked ? "border-accent bg-accent-strong/20" : "border-line";
              return (
                <label key={oi} className={`flex cursor-pointer items-start gap-2 rounded-lg border p-2 text-sm ${state}`}>
                  <input type="radio" name={`q-${slug}-${qi}`} className="mt-1 accent-accent" disabled={checked} checked={isPicked}
                    onChange={() => setPicked((p) => p.map((v, i) => (i === qi ? oi : v)))} />
                  <span>{o}{checked && isAnswer && <b className="ml-2 text-ok">✓ Correct</b>}{checked && isPicked && !isAnswer && <b className="ml-2 text-danger">✗ Your answer</b>}</span>
                </label>
              );
            })}
          </div>
          {checked && <p className="mt-2 text-sm text-muted"><b>Explanation:</b> {q.explanation}</p>}
        </fieldset>
      ))}
      <div className="flex flex-wrap items-center gap-3" aria-live="polite">
        {!checked ? (
          <Button tone="primary" onClick={check} disabled={!allAnswered}>Check answers</Button>
        ) : (
          <>
            <p className="text-lg font-semibold">Score: {score} / {questions.length}</p>
            <Button onClick={retry}>Try again</Button>
          </>
        )}
        {!checked && !allAnswered && <span className="text-sm text-muted">Answer every question to check.</span>}
      </div>
    </div>
  );
}