import { unified } from "unified";
import remarkParse from "remark-parse";
import { toString } from "mdast-util-to-string";

type Block = { text: string; heading?: number };

function blocks(content: string, magic: boolean): Block[] {
  if (!magic) return content.split(/\r?\n\r?\n/).map((text) => ({ text }));
  const result: Block[] = [];
  for (const node of unified().use(remarkParse).parse(content).children) {
    if (node.type === "list") {
      node.children.forEach((item, i) =>
        result.push({
          text:
            (node.ordered ? String((node.start ?? 1) + i) + ". " : "• ") +
            item.children.map((child) => toString(child)).join(" "),
        }),
      );
    } else if (node.type !== "definition" && node.type !== "thematicBreak") {
      result.push({
        text: toString(node),
        heading: node.type === "heading" ? node.depth : undefined,
      });
    }
  }
  return result;
}

export async function makeDocument(
  format: string,
  title: string,
  content: string,
  magic: boolean,
  markdown: string,
): Promise<Blob> {
  if (format === "md")
    return new Blob([markdown], { type: "text/markdown;charset=utf-8" });
  const parts = blocks(content, magic);
  if (format === "txt")
    return new Blob([magic ? parts.map((p) => p.text).join("\n\n") : content], {
      type: "text/plain;charset=utf-8",
    });
  if (parts[0]?.heading !== 1) parts.unshift({ text: title, heading: 1 });
  if (format === "docx") {
    const { Document, Paragraph, HeadingLevel, Packer, TextRun } =
      await import("docx");
    const children = parts.map(
      ({ text, heading }) =>
        new Paragraph({
          heading:
            heading === 1
              ? HeadingLevel.HEADING_1
              : heading
                ? HeadingLevel.HEADING_2
                : undefined,
          spacing: { after: 180, line: 320 },
          children: text
            .split(/\r?\n/)
            .map((line, i) => new TextRun({ text: line, break: i ? 1 : 0 })),
        }),
    );
    return Packer.toBlob(new Document({ sections: [{ children }] }));
  }
  if (format !== "pdf") throw Error("Unsupported format");
  const [{ default: pdf }, { default: fonts }] = await Promise.all([
    import("pdfmake/build/pdfmake.js"),
    import("pdfmake/build/vfs_fonts.js"),
  ]);
  const document = pdf.createPdf(
    {
      info: { title },
      defaultStyle: { fontSize: 11, lineHeight: 1.25 },
      content: parts.map(({ text, heading }) => ({
        text,
        bold: !!heading,
        fontSize: heading === 1 ? 21 : heading ? 15 : 11,
        margin: [0, heading ? 8 : 0, 0, 10],
      })),
    },
    undefined,
    undefined,
    fonts,
  );
  return new Promise<Blob>((resolve) => document.getBlob(resolve));
}
