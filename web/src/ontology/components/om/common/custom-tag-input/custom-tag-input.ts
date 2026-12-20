export type CustomTagInputValueFormat = "array" | "comma-string";

export type CustomTagInputModelValue = string[] | string | null | undefined;

export type CustomTagInputInvalidReason = "empty" | "duplicate" | "max-count" | "max-length";

const DEFAULT_SEPARATOR = ",";

const getSeparator = (separator?: string) => separator || DEFAULT_SEPARATOR;

export const normalizeTag = (value: string, trimValue = true) => {
  return trimValue ? value.trim() : value;
};

export const parseTags = (
  value: CustomTagInputModelValue,
  separator = DEFAULT_SEPARATOR,
  trimValue = true
) => {
  if (!value) {
    return [];
  }

  const source = Array.isArray(value) ? value : value.split(getSeparator(separator));

  return source.map((tag) => normalizeTag(tag, trimValue)).filter((tag) => tag.length > 0);
};

export const formatTags = (
  tags: string[],
  format: CustomTagInputValueFormat,
  separator = DEFAULT_SEPARATOR
) => {
  if (format === "comma-string") {
    return tags.join(getSeparator(separator));
  }

  return [...tags];
};
