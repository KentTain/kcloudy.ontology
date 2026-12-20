<script lang="ts">
import { X } from "lucide-vue-next";
import type { HTMLAttributes, PropType } from "vue";
import { computed, defineComponent, ref } from "vue";

import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import {
  type CustomTagInputInvalidReason,
  type CustomTagInputModelValue,
  type CustomTagInputValueFormat,
  formatTags,
  normalizeTag,
  parseTags,
} from "./custom-tag-input";

export interface CustomTagInputProps {
  allowDuplicate?: boolean;
  class?: HTMLAttributes["class"];
  clearable?: boolean;
  description?: string;
  disabled?: boolean;
  id?: string;
  label?: string;
  maxTagCount?: number;
  maxTagLength?: number;
  modelValue?: CustomTagInputModelValue;
  placeholder?: string;
  readonly?: boolean;
  separator?: string;
  trimValue?: boolean;
  valueFormat?: CustomTagInputValueFormat;
}

type CustomTagInputEmit = {
  (event: "update:modelValue", value: string[] | string): void;
  (event: "add", tag: string, tags: string[]): void;
  (event: "remove", tag: string, tags: string[]): void;
  (event: "clear"): void;
  (event: "invalid", reason: CustomTagInputInvalidReason, value: string): void;
};

let customTagInputId = 0;

export default defineComponent({
  components: {
    Badge,
    Label,
    X,
  },
  emits: ["update:modelValue", "add", "remove", "clear", "invalid"],
  name: "CustomTagInput",
  props: {
    allowDuplicate: {
      default: false,
      type: Boolean,
    },
    class: {
      default: undefined,
      type: null as unknown as PropType<HTMLAttributes["class"]>,
    },
    clearable: {
      default: false,
      type: Boolean,
    },
    description: {
      default: undefined,
      type: String,
    },
    disabled: {
      default: false,
      type: Boolean,
    },
    id: {
      default: undefined,
      type: String,
    },
    label: {
      default: undefined,
      type: String,
    },
    maxTagCount: {
      default: undefined,
      type: Number,
    },
    maxTagLength: {
      default: undefined,
      type: Number,
    },
    modelValue: {
      default: undefined,
      type: [Array, String] as PropType<CustomTagInputModelValue>,
    },
    placeholder: {
      default: "输入标签后按回车",
      type: String,
    },
    readonly: {
      default: false,
      type: Boolean,
    },
    separator: {
      default: ",",
      type: String,
    },
    trimValue: {
      default: true,
      type: Boolean,
    },
    valueFormat: {
      default: "array",
      type: String as PropType<CustomTagInputValueFormat>,
    },
  },
  setup(props, { emit }) {
    const typedEmit = emit as CustomTagInputEmit;
    const inputRef = ref<HTMLInputElement | null>(null);
    const inputValue = ref("");
    const isComposing = ref(false);
    const generatedId = `custom-tag-input-${++customTagInputId}`;

    const inputId = computed(() => props.id || generatedId);
    const isInteractive = computed(() => !props.disabled && !props.readonly);
    const tags = computed(() => parseTags(props.modelValue, props.separator, props.trimValue));
    const showPlaceholder = computed(() => tags.value.length === 0);

    const emitValue = (nextTags: string[]) => {
      typedEmit("update:modelValue", formatTags(nextTags, props.valueFormat, props.separator));
    };

    const focusInput = () => {
      if (!isInteractive.value) {
        return;
      }

      inputRef.value?.focus();
    };

    const emitInvalid = (reason: CustomTagInputInvalidReason, value: string) => {
      typedEmit("invalid", reason, value);
    };

    const addInputTag = () => {
      if (!isInteractive.value) {
        return;
      }

      const rawValue = inputValue.value;
      const nextTag = normalizeTag(rawValue, props.trimValue);

      if (!nextTag) {
        inputValue.value = "";
        emitInvalid("empty", rawValue);
        return;
      }

      if (typeof props.maxTagLength === "number" && nextTag.length > props.maxTagLength) {
        emitInvalid("max-length", rawValue);
        return;
      }

      if (typeof props.maxTagCount === "number" && tags.value.length >= props.maxTagCount) {
        emitInvalid("max-count", rawValue);
        return;
      }

      if (!props.allowDuplicate && tags.value.includes(nextTag)) {
        emitInvalid("duplicate", rawValue);
        return;
      }

      const nextTags = [...tags.value, nextTag];
      inputValue.value = "";
      emitValue(nextTags);
      typedEmit("add", nextTag, nextTags);
    };

    const removeTagAt = (index: number) => {
      if (!isInteractive.value) {
        return;
      }

      const currentTags = tags.value;
      const removedTag = currentTags[index];

      if (!removedTag) {
        return;
      }

      const nextTags = currentTags.filter((_, tagIndex) => tagIndex !== index);
      emitValue(nextTags);
      typedEmit("remove", removedTag, nextTags);
    };

    const clearTags = () => {
      if (!isInteractive.value || tags.value.length === 0) {
        return;
      }

      emitValue([]);
      typedEmit("clear");
    };

    const handleCompositionStart = () => {
      isComposing.value = true;
    };

    const handleCompositionEnd = () => {
      isComposing.value = false;
    };

    const handleKeydown = (event: KeyboardEvent) => {
      if (event.isComposing || isComposing.value) {
        return;
      }

      if (event.key === "Enter") {
        event.preventDefault();
        addInputTag();
        return;
      }

      if (event.key === "Backspace" && inputValue.value === "" && tags.value.length > 0) {
        event.preventDefault();
        removeTagAt(tags.value.length - 1);
      }
    };

    return {
      clearTags,
      cn,
      focusInput,
      handleCompositionEnd,
      handleCompositionStart,
      handleKeydown,
      inputId,
      inputRef,
      inputValue,
      isInteractive,
      props,
      removeTagAt,
      showPlaceholder,
      tags,
    };
  },
});
</script>

<template>
  <div class="space-y-2">
    <Label v-if="label" :for="inputId">{{ label }}</Label>

    <div
      :aria-disabled="disabled"
      :class="
				cn(
					'border-input bg-background ring-offset-background flex min-h-9 w-full cursor-text items-center gap-2 rounded-md border px-2 py-1 text-sm shadow-xs transition-[color,box-shadow] outline-none',
					'focus-within:border-ring focus-within:ring-ring/50',
					'aria-invalid:border-destructive aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40',
					(tags.length > 0 || inputValue) && 'items-start',
					disabled && 'cursor-not-allowed opacity-50',
					readonly && !disabled && 'cursor-default',
					props.class,
				)
			"
      @click="focusInput">
      <div class="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
        <Badge class="h-7 max-w-full rounded-md px-2 leading-5" variant="secondary" v-for="(tag, index) in tags" :key="`${tag}-${index}`">
          <span class="min-w-0 truncate" :title="tag">{{ tag }}</span>
          <button
            class="text-muted-foreground hover:text-destructive -mr-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded-sm transition-colors"
            type="button"
            v-if="isInteractive"
            :aria-label="`删除标签 ${tag}`"
            :title="`删除标签 ${tag}`"
            @click.stop="removeTagAt(index)">
            <X class="size-3" />
          </button>
        </Badge>

        <input
          class="placeholder:text-muted-foreground min-h-7 min-w-28 flex-1 border-none bg-transparent px-1 outline-none disabled:cursor-not-allowed"
          type="text"
          ref="inputRef"
          v-model="inputValue"
          :disabled="disabled"
          :id="inputId"
          :placeholder="showPlaceholder ? placeholder : ''"
          :readonly="readonly"
          @compositionend="handleCompositionEnd"
          @compositionstart="handleCompositionStart"
          @keydown="handleKeydown" />
      </div>

      <button
        aria-label="清空全部标签"
        class="text-muted-foreground hover:text-destructive mt-1 inline-flex size-5 shrink-0 items-center justify-center rounded-sm transition-colors"
        title="清空全部标签"
        type="button"
        v-if="clearable && isInteractive && tags.length > 0"
        @click.stop="clearTags">
        <X class="size-4" />
      </button>
    </div>

    <p class="text-muted-foreground text-sm" v-if="description">
      {{ description }}
    </p>
  </div>
</template>
