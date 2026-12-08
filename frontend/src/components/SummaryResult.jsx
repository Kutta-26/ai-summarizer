import React, { useState } from 'react';
import { Copy, Check, Download, AlignLeft, Sparkles } from 'lucide-react';

export function renderInlineBold(text, keyPrefix = 'bold') {
  if (typeof text !== 'string' || !text.includes('**')) {
    return text;
  }

  const nodes = [];
  let cursor = 0;
  let lastEmitted = 0;
  let spanIdx = 0;

  while (cursor < text.length) {
    const openIdx = text.indexOf('**', cursor);
    if (openIdx === -1) break;

    // Skip runs of 3+ asterisks (e.g. ****) so they remain literal
    if (
      (openIdx > 0 && text[openIdx - 1] === '*') ||
      text[openIdx + 2] === '*'
    ) {
      let runEnd = openIdx + 2;
      while (runEnd < text.length && text[runEnd] === '*') {
        runEnd++;
      }
      cursor = runEnd;
      continue;
    }

    // Opening ** must be followed by a non-whitespace, non-* character
    const afterOpen = text[openIdx + 2];
    if (!afterOpen || /\s/.test(afterOpen)) {
      cursor = openIdx + 2;
      continue;
    }

    // Find matching closing ** on the same line, preceded by non-whitespace/non-*
    let searchFrom = openIdx + 3;
    let closeIdx = -1;
    while (searchFrom < text.length) {
      const candidate = text.indexOf('**', searchFrom);
      if (candidate === -1) break;
      if (candidate + 2 < text.length && text[candidate + 2] === '*') {
        let runEnd = candidate + 2;
        while (runEnd < text.length && text[runEnd] === '*') {
          runEnd++;
        }
        searchFrom = runEnd;
        continue;
      }
      const beforeClose = text[candidate - 1];
      if (beforeClose && !/[\s*]/.test(beforeClose)) {
        closeIdx = candidate;
        break;
      }
      searchFrom = candidate + 2;
    }

    if (closeIdx === -1 || text.slice(openIdx + 2, closeIdx).includes('\n')) {
      cursor = openIdx + 2;
      continue;
    }

    if (openIdx > lastEmitted) {
      nodes.push(text.slice(lastEmitted, openIdx));
    }
    nodes.push(
      <strong key={`${keyPrefix}-${spanIdx++}`}>
        {text.slice(openIdx + 2, closeIdx)}
      </strong>
    );
    cursor = closeIdx + 2;
    lastEmitted = cursor;
  }

  if (nodes.length === 0) {
    return text;
  }

  if (lastEmitted < text.length) {
    nodes.push(text.slice(lastEmitted));
  }

  return nodes;
}

export function renderTextWithLineBreaks(text, keyPrefix = 'line') {
  if (typeof text !== 'string') return text;
  const lines = text.split('\n');
  if (lines.length === 1) {
    return renderInlineBold(text, keyPrefix);
  }
  const result = [];
  lines.forEach((line, idx) => {
    if (idx > 0) {
      result.push(<br key={`${keyPrefix}-br-${idx}`} />);
    }
    result.push(
      <React.Fragment key={`${keyPrefix}-seg-${idx}`}>
        {renderInlineBold(line, `${keyPrefix}-${idx}`)}
      </React.Fragment>
    );
  });
  return result;
}

export default function SummaryResult({ summary, title = "Generated Summary", metaInfo }) {
  const [copied, setCopied] = useState(false);

  if (!summary) return null;

  const wordCount = summary.trim() ? summary.trim().split(/\s+/).length : 0;
  const charCount = summary.length;
  const readingTimeMinutes = Math.max(1, Math.ceil(wordCount / 200));

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(summary);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback
      const textArea = document.createElement('textarea');
      textArea.value = summary;
      document.body.appendChild(textArea);
      textArea.select();
      document.execCommand('copy');
      document.body.removeChild(textArea);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownload = () => {
    const element = document.createElement('a');
    const file = new Blob([summary], { type: 'text/plain;charset=utf-8' });
    element.href = URL.createObjectURL(file);
    element.download = `summary-${Date.now()}.txt`;
    document.body.appendChild(element);
    element.click();
    document.body.removeChild(element);
  };

  return (
    <div className="summary-card">
      <div className="summary-header">
        <div className="summary-title-group">
          <Sparkles size={18} className="icon-sparkle" />
          <h3 className="summary-title">{title}</h3>
        </div>

        <div className="summary-actions">
          <button
            onClick={handleCopy}
            className={`btn-action ${copied ? 'btn-copied' : ''}`}
            title="Copy summary to clipboard"
          >
            {copied ? <Check size={16} /> : <Copy size={16} />}
            <span>{copied ? 'Copied' : 'Copy'}</span>
          </button>

          <button
            onClick={handleDownload}
            className="btn-action"
            title="Download summary as TXT"
          >
            <Download size={16} />
            <span>Download</span>
          </button>
        </div>
      </div>

      <div className="summary-meta-bar">
        <span className="meta-badge">{wordCount} words</span>
        <span className="meta-badge">{charCount} characters</span>
        <span className="meta-badge">~{readingTimeMinutes} min read</span>
        {metaInfo && <span className="meta-badge meta-custom">{metaInfo}</span>}
      </div>

      <div className="summary-body">
        <div className="summary-content markdown-output">
          {summary.split('\n\n').map((paragraph, pIdx) => {
            const trimmed = paragraph.trim();
            if (!trimmed) return null;

            // Render table if it looks like markdown table
            if (trimmed.includes('|') && trimmed.includes('---')) {
              const rows = trimmed.split('\n').filter((r) => r.trim());
              const headerRow = rows[0].split('|').filter((c) => c.trim());
              const bodyRows = rows.slice(2).map((r) => r.split('|').filter((c) => c.trim()));

              return (
                <div key={pIdx} className="table-responsive">
                  <table className="summary-table">
                    <thead>
                      <tr>
                        {headerRow.map((h, hIdx) => (
                          <th key={hIdx}>{renderInlineBold(h.trim(), `th-${pIdx}-${hIdx}`)}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {bodyRows.map((row, rIdx) => (
                        <tr key={rIdx}>
                          {row.map((cell, cIdx) => (
                            <td key={cIdx}>{renderInlineBold(cell.trim(), `td-${pIdx}-${rIdx}-${cIdx}`)}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              );
            }

            // Render markdown headings (# Header, ## Header, ### Header)
            if (/^#{1,6}\s+/.test(trimmed)) {
              const cleanHeading = trimmed.replace(/^#{1,6}\s+/, '').trim();
              return (
                <h4 key={pIdx} className="summary-section-heading">
                  <span className="section-title-pill">{renderInlineBold(cleanHeading, `h-${pIdx}`)}</span>
                </h4>
              );
            }

            // Render structured section titles (delta update and comparison sections)
            const sectionTitleMatch = trimmed.match(/^(\*\*)?(New Information|Changed Information|Removed Information|Unchanged Information|Overall Update|Document A Summary|Document B Summary|Similarities|Differences|Unique Information in Document A|Unique Information in Document B|Overall Comparison)(\*\*)?:?$/i);
            if (sectionTitleMatch) {
              const cleanTitle = sectionTitleMatch[2];
              return (
                <h4 key={pIdx} className="summary-section-heading">
                  <span className="section-title-pill">{cleanTitle}</span>
                </h4>
              );
            }

            // Render bullet points
            if (trimmed.startsWith('- ') || trimmed.startsWith('* ') || /^\d+\.\s/.test(trimmed)) {
              const lines = trimmed.split('\n');
              return (
                <ul key={pIdx} className="summary-list">
                  {lines.map((line, lIdx) => {
                    const cleanLine = line.replace(/^(\s*[-*]|\s*\d+\.)\s*/, '').trim();
                    if (!cleanLine) return null;
                    return <li key={lIdx}>{renderInlineBold(cleanLine, `li-${pIdx}-${lIdx}`)}</li>;
                  })}
                </ul>
              );
            }

            // Default paragraph
            return (
              <p key={pIdx} className="summary-paragraph">
                {renderTextWithLineBreaks(trimmed, `p-${pIdx}`)}
              </p>
            );
          })}
        </div>
      </div>
    </div>
  );
}
