import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Plugin } from 'unified';
import type { Root } from 'mdast';
import { cn } from '../../lib/cn';

interface MarkdownProps {
  children: string;
  /**
   * Render markdown h1/h2 at the 18px semibold style (and h3 at 16px) instead
   * of the 36px serif display. Use under a page-owned display heading so the
   * document title never stacks two identical serif headings.
   */
  demoteHeadings?: boolean;
  className?: string;
}

// Minimal mutable view of the mdast nodes this plugin touches. The frozen demo
// DB holds stale artifacts (empty list items, headings with no section body);
// this keeps the traversal self-contained without pulling transitive helpers.
interface MdNode {
  type: string;
  depth?: number;
  value?: string;
  children?: MdNode[];
}

// Concatenate every text value in a subtree, used to spot whitespace-only items.
function collectText(node: MdNode): string {
  let text = typeof node.value === 'string' ? node.value : '';
  if (node.children) {
    for (const child of node.children) {
      text += collectText(child);
    }
  }
  return text;
}

// Recursively drop empty list items, now-empty lists, and headings whose section
// has no body (immediately followed by a same-or-higher-level heading). Valid
// content is never touched.
function prune(parent: MdNode): void {
  if (!parent.children) return;
  const interim: MdNode[] = [];
  for (const child of parent.children) {
    prune(child);
    if (child.type === 'list' && child.children) {
      child.children = child.children.filter((item) => collectText(item).trim() !== '');
      if (child.children.length === 0) continue;
    }
    interim.push(child);
  }
  parent.children = interim.filter((child, index) => {
    if (child.type !== 'heading') return true;
    const next = interim[index + 1];
    const isEmptySection =
      next?.type === 'heading' &&
      typeof next.depth === 'number' &&
      typeof child.depth === 'number' &&
      next.depth <= child.depth;
    return !isEmptySection;
  });
}

const remarkSanitizeStale: Plugin<[], Root> = () => (tree) => {
  prune(tree as unknown as MdNode);
};

// Editorial rendering: serif display headings at 36px+, Inter body in graphite,
// hairline tables, and blockquotes styled as white cards.
const COMPONENTS: Components = {
  h1: ({ children }) => (
    <h1 className="mt-10 mb-4 font-display text-[30px] leading-[1.15] text-ink-black first:mt-0">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="mt-10 mb-4 font-display text-[26px] leading-[1.2] text-ink-black">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="mt-8 mb-3 text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
      {children}
    </h3>
  ),
  p: ({ children }) => (
    <p className="my-4 text-[16px] leading-[1.6] tracking-[-0.32px] text-graphite">{children}</p>
  ),
  a: ({ children, href }) => (
    <a href={href} className="text-signal-blue underline underline-offset-2 hover:opacity-60">
      {children}
    </a>
  ),
  ul: ({ children }) => (
    <ul className="my-4 list-disc space-y-2 pl-6 text-[16px] leading-[1.6] text-graphite">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="my-4 list-decimal space-y-2 pl-6 text-[16px] leading-[1.6] text-graphite">
      {children}
    </ol>
  ),
  li: ({ children }) => <li className="tracking-[-0.32px]">{children}</li>,
  blockquote: ({ children }) => (
    <blockquote className="my-6 border-l-2 border-signal-blue pl-5 font-display text-[18px] italic text-graphite">
      {children}
    </blockquote>
  ),
  code: ({ children }) => (
    <code className="rounded-[7px] bg-ash-mist px-1.5 py-0.5 font-mono text-[14px] text-ink-black">
      {children}
    </code>
  ),
  pre: ({ children }) => (
    <pre className="my-4 overflow-x-auto rounded-[16px] bg-ash-mist p-4 font-mono text-[14px] text-ink-black">
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div className="my-6 overflow-x-auto">
      <table className="w-full border-collapse text-[14px] text-graphite">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-b border-ash-mist px-3 py-2 text-left font-semibold text-ink-black">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-b border-ash-mist px-3 py-2 align-top">{children}</td>
  ),
  hr: () => <hr className="my-8 border-0 border-t border-ash-mist" />,
};

// Demoted headings: the page already owns the 36px serif display heading, so
// markdown h1/h2 step down to the 18px semibold rank and h3 to 16px.
const DEMOTED_COMPONENTS: Components = {
  ...COMPONENTS,
  h1: ({ children }) => (
    <h1 className="mt-8 mb-3 text-[18px] font-semibold tracking-[-0.36px] text-ink-black first:mt-0">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="mt-8 mb-3 text-[18px] font-semibold tracking-[-0.36px] text-ink-black">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="mt-6 mb-2 text-[16px] font-semibold tracking-[-0.32px] text-ink-black">
      {children}
    </h3>
  ),
};

export function Markdown({ children, demoteHeadings = false, className }: MarkdownProps) {
  return (
    <div className={cn('max-w-[720px] min-w-0 [overflow-wrap:anywhere]', className)}>
      <ReactMarkdown
        remarkPlugins={[[remarkGfm, { singleTilde: false }], remarkSanitizeStale]}
        components={demoteHeadings ? DEMOTED_COMPONENTS : COMPONENTS}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
