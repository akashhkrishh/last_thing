import  { useMemo } from "react";
import { marked } from "marked"; // make sure you have installed it: npm install marked

// Example usage
const MarkdownViewer = ({ markdown }: { markdown: string }) => {
  const html = useMemo(() => {
    return marked.parse(markdown || ""); // parse markdown to HTML
  }, [markdown]);

  return (
    <div
      className="prose text-sm"
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
};

export default MarkdownViewer;
