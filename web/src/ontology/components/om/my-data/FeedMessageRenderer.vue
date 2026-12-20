<script lang="ts" setup>
import { computed } from "vue";

type FeedMessageTokenType = "diff-added" | "diff-changed" | "diff-removed" | "strong" | "text";

interface FeedMessageToken {
  id: string;
  text: string;
  type: FeedMessageTokenType;
}

const props = defineProps<{
  message: string;
}>();

const tokens = computed(() => parseFeedMessage(props.message));

function parseFeedMessage(message: string): FeedMessageToken[] {
  if (!message.trim()) {
    return [];
  }

  if (typeof DOMParser === "undefined") {
    return [
      {
        id: "fallback-0",
        text: message,
        type: "text",
      },
    ];
  }

  const document = new DOMParser().parseFromString(message, "text/html");
  const result: FeedMessageToken[] = [];

  document.body.childNodes.forEach((node) => {
    result.push(...tokensFromNode(node));
  });

  return mergeAdjacentTextTokens(result).map((token, index) => ({
    ...token,
    id: `${token.type}-${index}`,
  }));
}

function tokensFromNode(
  node: ChildNode,
  inheritedType: FeedMessageTokenType = "text"
): FeedMessageToken[] {
  if (node.nodeType === Node.TEXT_NODE) {
    return parseStrongMarkdown(node.textContent ?? "", inheritedType);
  }

  if (!(node instanceof HTMLElement)) {
    return parseStrongMarkdown(node.textContent ?? "", inheritedType);
  }

  if (node.tagName === "BR") {
    return textToken("\n", inheritedType);
  }

  const type = getAllowedType(node) ?? inheritedType;
  const tokens: FeedMessageToken[] = [];

  node.childNodes.forEach((child) => {
    tokens.push(...tokensFromNode(child, type));
  });

  return tokens.length ? tokens : parseStrongMarkdown(node.textContent ?? "", type);
}

function getAllowedType(element: HTMLElement): FeedMessageTokenType | undefined {
  if (element.tagName === "SPAN" && element.dataset.diff === "true") {
    if (element.classList.contains("diff-added")) {
      return "diff-added";
    }
    if (element.classList.contains("diff-removed")) {
      return "diff-removed";
    }
    if (element.classList.contains("diff-changed")) {
      return "diff-changed";
    }
  }

  if (element.tagName === "B" || element.tagName === "STRONG") {
    return "strong";
  }

  return undefined;
}

function textToken(text: string, type: FeedMessageTokenType): FeedMessageToken[] {
  return text ? [{ id: "", text, type }] : [];
}

function parseStrongMarkdown(text: string, type: FeedMessageTokenType): FeedMessageToken[] {
  if (!text.includes("**")) {
    return textToken(text, type);
  }

  const tokens: FeedMessageToken[] = [];
  const pattern = /\*\*([^*]+)\*\*/g;
  let lastIndex = 0;
  let match = pattern.exec(text);

  while (match) {
    if (match.index > lastIndex) {
      tokens.push(...textToken(text.slice(lastIndex, match.index), type));
    }

    tokens.push(...textToken(match[1] ?? "", "strong"));
    lastIndex = pattern.lastIndex;
    match = pattern.exec(text);
  }

  if (lastIndex < text.length) {
    tokens.push(...textToken(text.slice(lastIndex), type));
  }

  return tokens;
}

function mergeAdjacentTextTokens(tokens: FeedMessageToken[]): FeedMessageToken[] {
  return tokens.reduce<FeedMessageToken[]>((result, token) => {
    const previous = result.at(-1);
    if (previous?.type === token.type) {
      previous.text += token.text;
      return result;
    }

    result.push({ ...token });
    return result;
  }, []);
}
</script>

<template>
  <span class="whitespace-pre-line">
    <span
      v-for="token in tokens"
      :key="token.id"
      :class="{
        'font-semibold': token.type === 'strong',
        'font-semibold text-[#087443]': token.type === 'diff-added',
        'font-semibold text-[#b42318] line-through': token.type === 'diff-removed',
        'font-semibold text-[#b54708]': token.type === 'diff-changed',
      }"
      >{{ token.text }}</span
    >
  </span>
</template>
