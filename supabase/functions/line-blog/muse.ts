// Muse 動画の依頼まわりの、通信をしない関数だけを置く（テストしやすくするため）

export type MuseRow = {
  no: number;
  post_id: string;
  post_at: string;
  pose: string;
  hook_text: string;
  prompt_ja: string;
  prompt_en: string;
};

export type LineMessage =
  | { type: "text"; text: string }
  | { type: "image"; originalContentUrl: string; previewImageUrl: string };

const WD = ["日", "月", "火", "水", "木", "金", "土"];

export function circled(no: number): string {
  return no >= 1 && no <= 20 ? String.fromCharCode(0x2460 + no - 1) : `(${no})`;
}

/** 投稿日時を日本時間で「12/11（金）昼12:25」の形にする */
export function slotLabel(postAt: string): string {
  const j = new Date(new Date(postAt).getTime() + 9 * 3600 * 1000);
  const h = j.getUTCHours();
  const part = h < 11 ? "朝" : h < 17 ? "昼" : "夜";
  const mm = String(j.getUTCMinutes()).padStart(2, "0");
  return `${j.getUTCMonth() + 1}/${j.getUTCDate()}（${WD[j.getUTCDay()]}）${part}${h}:${mm}`;
}

/** 「12/11 昼」のような短い形（受け取りの返事用） */
export function shortSlot(postAt: string): string {
  const s = slotLabel(postAt);
  return s.replace(/（.）/, " ").replace(/\d+:\d+$/, "");
}

/** 週の依頼を、LINE の push 1回ぶん（5件まで）ずつに分けて返す */
export function museMessages(rows: MuseRow[], base: string): LineMessage[][] {
  const all: LineMessage[] = [{
    type: "text",
    text: `🎬 今週の Muse 動画のお願い（${rows.length}本）\n` +
      `このあと届く画像を Muse に参考画像として渡し、プロンプトを貼って動画を作ってください。\n` +
      `できたら番号の順に、このトークに動画を送ってください（番号を変えたいときは、先に「5」のように番号だけ送る）。\n` +
      `届かなかったリールは、いつものまま投稿します。`,
  }];
  for (const r of [...rows].sort((a, b) => a.no - b.no)) {
    all.push({
      type: "image",
      originalContentUrl: `${base}/assets/characters/bear_${r.pose}.png`,
      previewImageUrl: `${base}/assets/characters/line/bear_${r.pose}.jpg`,
    });
    all.push({
      type: "text",
      text: `${circled(r.no)} ${slotLabel(r.post_at)}のリール「${r.hook_text}」\n` +
        `保存名：${r.post_id}.mp4\n\n日本語：${r.prompt_ja}\n\nEnglish：${r.prompt_en}`,
    });
  }
  const chunks: LineMessage[][] = [];
  for (let i = 0; i < all.length; i += 5) chunks.push(all.slice(i, i + 5));
  return chunks;
}

// ---- 受け取りの番号の割り当て ----
export type SlotRow = { id: number; no: number; post_at: string; status: string; reserved_at: string | null };

export const LEAD_MIN = 40;      // 投稿のこれより前でないと差し替えない
export const RESERVE_MIN = 10;   // 番号の指定が有効な時間

/** 送られてきた動画を入れる行を選ぶ。なければ null */
export function pickSlot(rows: SlotRow[], now: Date): SlotRow | null {
  const t = now.getTime();
  const open = rows.filter((r) => r.status === "sent" && new Date(r.post_at).getTime() > t + LEAD_MIN * 60000);
  const reserved = open
    .filter((r) => r.reserved_at && t - new Date(r.reserved_at).getTime() <= RESERVE_MIN * 60000)
    .sort((a, b) => new Date(b.reserved_at!).getTime() - new Date(a.reserved_at!).getTime());
  if (reserved.length) return reserved[0];
  open.sort((a, b) => new Date(a.post_at).getTime() - new Date(b.post_at).getTime() || a.no - b.no);
  return open[0] || null;
}

/** 「⑤」「５」「5」「5番」→ 5。1〜14 以外や、ほかの文字が混ざるものは null */
export function parseNo(text: string): number | null {
  const t = text.trim();
  let n: number | null = null;
  const c = t.match(/^([①-⑳])$/);
  if (c) n = c[1].charCodeAt(0) - 0x2460 + 1;
  const d = t.replace(/[０-９]/g, (x) => String.fromCharCode(x.charCodeAt(0) - 0xfee0)).match(/^(\d{1,2})\s*番?$/);
  if (d) n = parseInt(d[1]);
  return n !== null && n >= 1 && n <= 14 ? n : null;
}
