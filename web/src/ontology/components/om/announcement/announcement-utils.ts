import type { AnnouncementDetails, FeedThread } from "@/ontology/api/om";

export interface AnnouncementEntityContext {
  deleted?: boolean;
  fqn: string;
  name?: string;
  type: string;
}

export function announcementEntityName(entity?: Pick<AnnouncementEntityContext, "fqn" | "name">) {
  return entity?.name || entity?.fqn || "-";
}

export function getEntityFeedLink(entityType: string, fullyQualifiedName: string) {
  return `<#E::${entityType}::${fullyQualifiedName}>`;
}

export function announcementDetails(thread: FeedThread) {
  return thread.announcement ?? thread.announcementDetails;
}

export function isAnnouncementActive(
  announcement: AnnouncementDetails | undefined,
  now = Date.now()
) {
  if (!announcement) {
    return false;
  }

  return now > announcement.startTime && now < announcement.endTime;
}

export function formatAnnouncementDateTime(timestamp?: number) {
  if (!timestamp) {
    return "--";
  }

  return new Intl.DateTimeFormat("zh-CN", {
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(new Date(timestamp));
}

export function formatAnnouncementDateTimeWithZone(timestamp?: number) {
  if (!timestamp) {
    return "--";
  }

  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) {
    return "--";
  }

  const timezoneOffset = -date.getTimezoneOffset();
  const offsetSign = timezoneOffset >= 0 ? "+" : "-";
  const offsetHours = `${Math.floor(Math.abs(timezoneOffset) / 60)}`.padStart(2, "0");
  const offsetMinutes = `${Math.abs(timezoneOffset) % 60}`.padStart(2, "0");
  const localParts = toLocalIsoParts(date);

  return `${localParts.date} ${localParts.time} (UTC${offsetSign}${offsetHours}:${offsetMinutes})`;
}

export function formatAnnouncementRelativeTime(timestamp?: number) {
  if (!timestamp) {
    return "未知时间";
  }

  const date = new Date(timestamp);
  const value = date.getTime();
  if (Number.isNaN(value)) {
    return "未知时间";
  }

  const diffSeconds = Math.max(0, Math.floor((Date.now() - value) / 1000));
  if (diffSeconds < 60) {
    return "刚刚";
  }

  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) {
    return `${diffMinutes} 分钟前`;
  }

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return `${diffHours} 小时前`;
  }

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) {
    return `${diffDays} 天前`;
  }

  return formatAnnouncementDateTime(timestamp);
}

export function formatAnnouncementSchedule(announcement: AnnouncementDetails | undefined) {
  if (!announcement) {
    return "--";
  }

  return `${formatAnnouncementDateTimeWithZone(announcement.startTime)} 至 ${formatAnnouncementDateTimeWithZone(announcement.endTime)}`;
}

export function dateInputFromTimestamp(timestamp?: number) {
  if (!timestamp) {
    return "";
  }

  return toLocalIsoParts(new Date(timestamp)).date;
}

function toLocalIsoParts(date: Date) {
  const year = date.getFullYear();
  const month = `${date.getMonth() + 1}`.padStart(2, "0");
  const day = `${date.getDate()}`.padStart(2, "0");
  const hours = `${date.getHours()}`.padStart(2, "0");
  const minutes = `${date.getMinutes()}`.padStart(2, "0");

  return {
    date: `${year}-${month}-${day}`,
    time: `${hours}:${minutes}`,
  };
}
