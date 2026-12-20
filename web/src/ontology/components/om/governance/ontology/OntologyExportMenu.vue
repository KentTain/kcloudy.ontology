<script lang="ts" setup>
import { DownloadIcon, FileCode2Icon, ImageIcon } from "lucide-vue-next";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { metadataClient } from "@/ontology/api/om";

const props = defineProps<{
  exportableGlossaryId?: string;
  rdfEnabled?: boolean;
}>();

const emit = defineEmits<{
  exportPng: [];
  exportSvg: [];
}>();

function downloadText(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

async function exportRdf(format: "rdfxml" | "turtle") {
  if (!props.exportableGlossaryId) {
    return;
  }
  try {
    const content = await metadataClient.api.ontology.exportGlossaryAsOntology({
      format,
      glossaryId: props.exportableGlossaryId,
    });
    downloadText(
      format === "turtle" ? "ontology.ttl" : "ontology.rdf",
      String(content ?? ""),
      format === "turtle" ? "text/turtle" : "application/rdf+xml"
    );
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "RDF 导出失败");
  }
}
</script>

<template>
  <DropdownMenu>
    <DropdownMenuTrigger as-child>
      <Button size="icon-sm" type="button" variant="outline">
        <DownloadIcon class="size-4" />
        <span class="sr-only">导出</span>
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" class="w-56">
      <DropdownMenuLabel>导出图谱</DropdownMenuLabel>
      <DropdownMenuItem @click="emit('exportPng')">
        <ImageIcon class="mr-2 size-4" />
        PNG
      </DropdownMenuItem>
      <DropdownMenuItem @click="emit('exportSvg')">
        <FileCode2Icon class="mr-2 size-4" />
        SVG 栅格包装
      </DropdownMenuItem>
      <template v-if="rdfEnabled && exportableGlossaryId">
        <DropdownMenuSeparator />
        <DropdownMenuLabel>RDF</DropdownMenuLabel>
        <DropdownMenuItem @click="exportRdf('turtle')">Turtle (.ttl)</DropdownMenuItem>
        <DropdownMenuItem @click="exportRdf('rdfxml')">RDF/XML (.rdf)</DropdownMenuItem>
      </template>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
