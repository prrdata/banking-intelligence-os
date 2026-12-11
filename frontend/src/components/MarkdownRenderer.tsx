import React from 'react';

const INLINE_TOKEN_RE = /(\*\*[^*]+\*\*|`[^`]+`|\[(?:POL|SOP|CIR|PRD)-[A-Z0-9-]+[^\]]*\]|\*[^*]+\*)/g;

export function renderInlineMarkdown(text: string): React.ReactNode[] {
  const parts = text.split(INLINE_TOKEN_RE);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={i} className="font-semibold text-[#0F2942]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={i}
          className="px-1.5 py-0.5 mx-0.5 rounded-md bg-slate-100 border border-slate-200/80 text-[#0F2942] text-[12px] font-medium"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('[') && part.endsWith(']') && /^\[(POL|SOP|CIR|PRD)-/.test(part)) {
      const shortTag = part.slice(1, -1).split('§')[0].trim();
      return (
        <span
          key={i}
          title={part.slice(1, -1)}
          className="inline-flex items-center px-2 py-0.5 mx-1 rounded-md bg-[#FBF6EA] border border-[#EAD7AD] text-[#9A6B16] text-[11px] font-semibold align-middle"
        >
          {shortTag}
        </span>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={i} className="italic text-slate-600">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

export function MarkdownRenderer({
  text,
  compact = false,
}: {
  text: string;
  compact?: boolean;
}) {
  const lines = text.split('\n');
  return (
    <div className={`${compact ? 'space-y-1.5 text-[13px]' : 'space-y-2 text-[13.5px]'} leading-[1.6] text-slate-700`}>
      {lines.map((rawLine, idx) => {
        const line = rawLine.trimEnd();
        const trimmed = line.trim();
        if (!trimmed) return null;

        if (trimmed.startsWith('### ')) {
          return (
            <h4
              key={idx}
              className="text-[14px] font-semibold text-[#0F2942] tracking-[-0.01em] pt-1.5 first:pt-0"
            >
              {renderInlineMarkdown(trimmed.slice(4))}
            </h4>
          );
        }

        if (trimmed.startsWith('- ')) {
          const nested = rawLine.startsWith('  ');
          return (
            <div key={idx} className={`flex items-start gap-2 ${nested ? 'pl-5' : 'pl-0.5'}`}>
              <span
                className={`mt-2 w-1.5 h-1.5 rounded-full shrink-0 ${
                  nested ? 'bg-slate-400' : 'bg-[#0D7C66]'
                }`}
              />
              <div className="flex-1">{renderInlineMarkdown(trimmed.slice(2))}</div>
            </div>
          );
        }

        const numMatch = trimmed.match(/^(\d+)\.\s+(.*)$/);
        if (numMatch) {
          return (
            <div key={idx} className="flex items-start gap-2.5 pl-0.5">
              <span className="mt-0.5 w-5 h-5 rounded-full bg-slate-100 border border-slate-200 text-[#0F2942] text-[11px] font-semibold flex items-center justify-center shrink-0 num">
                {numMatch[1]}
              </span>
              <div className="flex-1">{renderInlineMarkdown(numMatch[2])}</div>
            </div>
          );
        }

        return <p key={idx}>{renderInlineMarkdown(trimmed)}</p>;
      })}
    </div>
  );
}
