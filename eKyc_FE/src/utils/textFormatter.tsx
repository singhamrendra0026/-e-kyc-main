import logger from "./logger";
import { marked } from "marked";
import DOMPurify from "dompurify";

const convertQuotedTextToMarkdown = (text: string): string => {
    // Regular expression to match text within double quotes
    const doubleQuoteRegex = /"([^"]*)"/g;

    // Regular expression to match text within single quotes (but not apostrophes in contractions)
    const singleQuoteRegex = /(?<![a-zA-Z])'([^']+)'(?![a-zA-Z])/g;

    const matches: Array<{
        index: number;
        length: number;
        text: string;
        originalMatch: string;
    }> = [];
    let match;

    // Find all double quote matches
    while ((match = doubleQuoteRegex.exec(text)) !== null) {
        matches.push({
            index: match.index,
            length: match[0].length,
            text: match[1],
            originalMatch: match[0],
        });
    }

    // Find all single quote matches (excluding contractions)
    while ((match = singleQuoteRegex.exec(text)) !== null) {
        const beforeChar = match.index > 0 ? text[match.index - 1] : " ";
        const afterChar =
            match.index + match[0].length < text.length
                ? text[match.index + match[0].length]
                : " ";

        // Skip if it looks like a contraction (letter before or after the quote)
        if (!/[a-zA-Z]/.test(beforeChar) && !/[a-zA-Z]/.test(afterChar)) {
            matches.push({
                index: match.index,
                length: match[0].length,
                text: match[1],
                originalMatch: match[0],
            });
        }
    }

    // Sort matches by index (reverse order to avoid position shifting)
    matches.sort((a, b) => b.index - a.index);

    // Replace quoted text with markdown bold syntax
    let result = text;
    for (const matchItem of matches) {
        // Replace the quoted text with markdown bold
        result =
            result.substring(0, matchItem.index) +
            `**${matchItem.text}**` +
            result.substring(matchItem.index + matchItem.length);
    }

    return result;
};

const parseMarkdown = (text: string): string => {
    try {
        const parsed = marked.parse(text);
        // Handle both sync and async returns
        if (typeof parsed === "string") {
            return parsed;
        }
        // If it's a Promise, we'll handle it differently, but for now return the string
        return String(parsed);
    } catch (error) {
        logger.error("Error parsing markdown:", error);
        return text; // Return original text if parsing fails
    }
};

export const FormattedText: React.FC<{
    text: string;
}> = ({ text }) => {
    // First, normalize newlines - convert literal \n strings to actual newlines
    const normalizedText = text.replace(/\\n/g, '\n');
    // Markdown treats single \n as space; "  \n" is a line break. So preserve newlines as <br>.
    const withLineBreaks = normalizedText.replace(/\n/g, '  \n');
    // Convert quoted text to markdown bold format
    const textWithQuotedBold = convertQuotedTextToMarkdown(withLineBreaks);
    // Then parse the entire text as markdown
    const markdownHtml = parseMarkdown(textWithQuotedBold);

    // const sanitizeOptions = {
    //     ALLOWED_TAGS: [
    //         "p",
    //         "br",
    //         "strong",
    //         "em",
    //         "u",
    //         "h1",
    //         "h2",
    //         "h3",
    //         "h4",
    //         "h5",
    //         "h6",
    //         "ul",
    //         "ol",
    //         "li",
    //         "code",
    //         "pre",
    //         "blockquote",
    //         "a",
    //         "img",
    //         "div",
    //         "span",
    //     ],
    //     ALLOWED_ATTR: ["href", "src", "alt", "title", "target", "rel", "class"],
    // }
    const sanitizedHtml = DOMPurify.sanitize(markdownHtml);

    return (
        <span
            dangerouslySetInnerHTML={{ __html: sanitizedHtml }}
            style={{
                display: "block",
            }}
            className="formatted-text-markdown"
        />
    );
};
