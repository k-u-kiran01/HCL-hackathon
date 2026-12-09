import Markdown from 'react-markdown';

export function SafeMarkdown({ content }: { content: string }) {
  return (
    <div className="prose prose-invert prose-sm max-w-none text-slate-200 [&_code]:rounded [&_code]:bg-[#0B1120] [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs [&_code]:text-cyan-300 [&_h1]:text-base [&_h1]:font-semibold [&_h2]:text-sm [&_h2]:font-semibold [&_h3]:text-xs [&_h3]:font-semibold [&_h3]:uppercase [&_h3]:tracking-wider [&_h3]:text-slate-300 [&_li]:my-0.5 [&_p]:my-1.5 [&_ul]:my-1.5 [&_ul]:list-disc [&_ul]:pl-5">
      <Markdown skipHtml>{content}</Markdown>
    </div>
  );
}
