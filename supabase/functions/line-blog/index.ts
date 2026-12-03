import { createClient } from "npm:@supabase/supabase-js@2";
import { circled, LEAD_MIN, type LineMessage, museMessages, parseNo, pickSlot, shortSlot } from "./muse.ts";

const RAW_BASE = "https://raw.githubusercontent.com/act-thrive/ig-content/main";

const WP = "https://ai-work-note.com";
const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);

const cache: Record<string, string> = {};
async function secret(name: string): Promise<string> {
  if (cache[name]) return cache[name];
  const { data, error } = await sb.rpc("app_secret", { secret_name: name });
  if (error || !data) throw new Error("secret missing: " + name);
  cache[name] = data as string;
  return cache[name];
}

async function wpAuth(): Promise<string> {
  const u = Deno.env.get("WP_USER") || await secret("wp_user");
  const p = Deno.env.get("WP_APP_PASSWORD") || await secret("wp_app_password");
  return "Basic " + btoa(unescape(encodeURIComponent(u + ":" + p.replace(/\s+/g, ""))));
}

async function wp(path: string, init: RequestInit = {}) {
  const res = await fetch(WP + "/wp-json/wp/v2" + path, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: await wpAuth(), ...(init.headers || {}) },
  });
  const text = await res.text();
  let json: any = null;
  try { json = JSON.parse(text); } catch { /* ignore */ }
  if (!res.ok) throw new Error(`WordPress ${res.status}: ${(json && json.message) || text.slice(0, 200)}`);
  return json;
}

function msgs(texts: string[]) {
  return texts.filter((t) => t && t.trim()).slice(0, 5).map((t) => ({ type: "text", text: t.slice(0, 4900) }));
}

async function linePush(...texts: string[]) {
  const tok = await secret("line_channel_access_token");
  const to = await secret("line_user_id");
  const res = await fetch("https://api.line.me/v2/bot/message/push", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + tok },
    body: JSON.stringify({ to, messages: msgs(texts) }),
  });
  const body = await res.text();
  if (!res.ok) throw new Error(`LINE push ${res.status}: ${body.slice(0, 300)}`);
  return `LINE push ${res.status}`;
}

// 文字以外（画像など）も送れる push。messages は5件まで
async function linePushRaw(messages: LineMessage[]) {
  const tok = await secret("line_channel_access_token");
  const to = await secret("line_user_id");
  const res = await fetch("https://api.line.me/v2/bot/message/push", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + tok },
    body: JSON.stringify({ to, messages }),
  });
  const body = await res.text();
  if (!res.ok) throw new Error(`LINE push ${res.status}: ${body.slice(0, 300)}`);
}

// 週の Muse 動画の依頼を LINE で送る
async function museSend(weekStart: string): Promise<string> {
  const { data, error } = await sb.from("muse_requests")
    .select("no,post_id,post_at,pose,hook_text,prompt_ja,prompt_en")
    .eq("week_start", weekStart).order("no");
  if (error) throw new Error(error.message);
  if (!data || !data.length) throw new Error("no muse rows for " + weekStart);
  const chunks = museMessages(data, RAW_BASE);
  for (const c of chunks) await linePushRaw(c);
  return `sent ${data.length} rows in ${chunks.length} pushes`;
}

// ---- Muse 動画の受け取り ----
async function openMuseRows() {
  const since = new Date(Date.now() + LEAD_MIN * 60000).toISOString();
  const { data, error } = await sb.from("muse_requests")
    .select("id,no,week_start,post_id,post_at,status,reserved_at")
    .eq("status", "sent").gt("post_at", since).order("post_at");
  if (error) throw new Error(error.message);
  return data || [];
}

// 「5」などの番号だけの文字：次の動画をその番号に入れる
async function museReserve(no: number): Promise<string> {
  const row = (await openMuseRows()).find((r: any) => r.no === no);
  if (!row) return `${circled(no)} は、もう動画が入っているか、投稿の時刻が近いため入れられません。`;
  await sb.from("muse_requests").update({ reserved_at: new Date().toISOString() }).eq("id", row.id);
  return `次の動画を ${circled(no)} ${shortSlot(row.post_at)}のリールに入れます。`;
}

async function lineContent(messageId: string): Promise<Uint8Array> {
  const tok = await secret("line_channel_access_token");
  const h = { Authorization: "Bearer " + tok };
  for (let i = 0; i < 25; i++) {
    const res = await fetch(`https://api-data.line.me/v2/bot/message/${messageId}/content`, { headers: h });
    if (res.status === 200) return new Uint8Array(await res.arrayBuffer());
    if (res.status !== 202) throw new Error(`LINE content ${res.status}`);
    await res.body?.cancel();
    const st = await fetch(`https://api-data.line.me/v2/bot/message/${messageId}/content/transcoding`, { headers: h });
    const js = await st.json().catch(() => ({}));
    if (js.status === "failed") throw new Error("LINE transcoding failed");
    await new Promise((r) => setTimeout(r, 2000));
  }
  throw new Error("LINE content timeout");
}

// 動画が届いたとき：保存して番号に割り当て、結果の文字を返す
async function museReceive(messageId: string): Promise<string> {
  const rows = await openMuseRows();
  const row = pickSlot(rows, new Date()) as any;
  if (!row) return "今週の分はもう全部そろっています（または、投稿の時刻が近いリールしか残っていません）。";
  let bytes: Uint8Array;
  try { bytes = await lineContent(messageId); }
  catch (e) { return "受け取れませんでした。もう一度送ってください。（" + String(e).slice(0, 80) + "）"; }
  const path = `${row.week_start}/${String(row.no).padStart(2, "0")}_${row.post_id}.mp4`;
  const up = await sb.storage.from("muse").upload(path, bytes, { contentType: "video/mp4", upsert: true });
  if (up.error) return "受け取れませんでした。もう一度送ってください。（保存に失敗）";
  await sb.from("muse_requests").update({
    status: "received", video_path: path, line_message_id: messageId,
    received_at: new Date().toISOString(), reserved_at: null, error: null,
  }).eq("id", row.id);
  const left = rows.filter((r: any) => r.id !== row.id).length;
  return `${circled(row.no)} ${shortSlot(row.post_at)}のリールに入れます（あと${left}本）`;
}

async function lineReply(replyToken: string, ...texts: string[]) {
  const tok = await secret("line_channel_access_token");
  await fetch("https://api.line.me/v2/bot/message/reply", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + tok },
    body: JSON.stringify({ replyToken, messages: msgs(texts) }),
  });
}

const HELP =
  "使い方（返信する言葉）\n" +
  "・おまかせ公開 … 感想の案とA8リンクを自動で入れて公開\n" +
  "・感想 ＋文章 … 感想を自分の文章に差し替え（そのあと「おまかせ公開」）\n" +
  "・公開 … WordPressで自分で埋めた下書きを公開\n" +
  "・見送り … 公開しない\n" +
  "・一覧 … 公開待ちの一覧\n" +
  "※「おまかせ公開 12」のように番号を付けると、その下書きが対象になります";

function esc(s: string) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function a8Block(row: any): string {
  if (row.a8_html && row.a8_html.trim()) return row.a8_html.trim();
  if (row.a8_url && row.a8_url.trim()) {
    const label = row.a8_program ? `${esc(row.a8_program)}の公式サイトを見る` : "公式サイトを見る";
    return `<p><a href="${esc(row.a8_url.trim())}" rel="nofollow sponsored noopener" target="_blank">${label}</a></p>`;
  }
  return "";
}

function draftMessages(row: any, edit: string): string[] {
  const hasImp = !!(row.impression_draft && row.impression_draft.trim());
  const hasA8 = !!((row.a8_url && row.a8_url.trim()) || (row.a8_html && row.a8_html.trim()));
  const head =
    `【ブログ下書き No.${row.id}】\n${row.title}\n\n${row.summary ? row.summary + "\n\n" : ""}` +
    `▼公開のしかた\n` +
    `A. いちばん簡単：下の「感想の案」と「A8リンク」でよければ「おまかせ公開」と返信 → 自動で入れて公開します\n` +
    `B. 感想を直したいとき：感想の案を長押しでコピー → 手直しして「感想 」のあとに貼って送信 → そのあと「おまかせ公開」\n` +
    `C. WordPressで直接直す場合：下書きを編集して保存 → 「公開」と返信\n${edit}\n\n` +
    `やめるときは「見送り」`;
  const imp = hasImp
    ? `▼筆者の感想の案（次のメッセージをそのままコピーできます）`
    : `▼筆者の感想の案がありません。「感想 」のあとに3行ほど書いて送ってください。`;
  const a8 = hasA8
    ? `▼A8リンク（${row.a8_program || "広告"}）\n${row.a8_url || "（HTMLコードで登録済み）"}`
    : `▼このテーマに合うA8の広告リンクはまだありません。\n「おまかせ公開」ではリンク欄を消して公開します。`;
  return hasImp ? [head, imp, row.impression_draft.trim(), a8] : [head, imp, a8];
}

async function createDraft(id: number) {
  const { data: row, error } = await sb.from("blog_queue").select("*").eq("id", id).single();
  if (error || !row) throw new Error("queue row not found");
  try {
    const post = await wp("/posts", { method: "POST", body: JSON.stringify({ title: row.title, content: row.content, status: "draft" }) });
    const edit = `${WP}/wp-admin/post.php?post=${post.id}&action=edit`;
    await sb.from("blog_queue").update({ status: "wp_draft", wp_post_id: post.id, error: null, updated_at: new Date().toISOString() }).eq("id", id);
    try { await linePush(...draftMessages(row, edit)); }
    catch (le) { await sb.from("blog_queue").update({ error: String(le) }).eq("id", id); }
  } catch (e) {
    await sb.from("blog_queue").update({ status: "error", error: String(e), updated_at: new Date().toISOString() }).eq("id", id);
    await linePush(`【ブログ下書き No.${id}】WordPressへの下書き保存に失敗しました。\n${String(e).slice(0, 300)}`);
  }
}

async function resend(id: number) {
  const { data: row } = await sb.from("blog_queue").select("*").eq("id", id).single();
  if (!row || !row.wp_post_id) throw new Error("row not ready");
  return await linePush(...draftMessages(row, `${WP}/wp-admin/post.php?post=${row.wp_post_id}&action=edit`));
}

const PR_NOTE = `<p>※この記事にはアフィリエイト広告（PR）を含みます。</p>`;

// 公開済みの記事に、あとからA8リンクを追加する（PR表記がなければ冒頭に入れる）
async function addA8(id: number, linkId: number, intro: string) {
  const { data: row } = await sb.from("blog_queue").select("*").eq("id", id).single();
  if (!row || !row.wp_post_id) throw new Error("row not found");
  const { data: link } = await sb.from("a8_links").select("*").eq("id", linkId).single();
  if (!link) throw new Error("a8 link not found");
  const post = await wp(`/posts/${row.wp_post_id}?context=edit`);
  let raw: string = post.content?.raw || "";
  if (raw.includes(link.url) || (link.html && raw.includes(link.url.split("a8mat=")[1] || "@@"))) return "already";
  const block = `<h2>あわせて検討したいサービス</h2>${intro ? `<p>${esc(intro)}</p>` : ""}${link.html || a8Block({ a8_url: link.url, a8_program: link.program })}`;
  const faq = raw.search(/<h2[^>]*>\s*よくある質問/);
  raw = faq >= 0 ? raw.slice(0, faq) + block + raw.slice(faq) : raw + block;
  if (!/(PR|広告)/.test(raw.slice(0, 400))) raw = PR_NOTE + raw;
  await wp(`/posts/${row.wp_post_id}`, { method: "POST", body: JSON.stringify({ content: raw }) });
  await sb.from("blog_queue").update({ a8_program: row.a8_program || link.program, updated_at: new Date().toISOString() }).eq("id", id);
  return "added";
}

async function pickRow(n: number | null) {
  let q = sb.from("blog_queue").select("*").eq("status", "wp_draft");
  if (n) q = q.eq("id", n);
  const { data } = await q.order("id", { ascending: false }).limit(1);
  return data && data[0];
}

function normalize(text: string) {
  return text.trim().replace(/[　]/g, " ").replace(/[０-９]/g, (d) => String.fromCharCode(d.charCodeAt(0) - 0xfee0));
}

async function handleText(text: string): Promise<string[]> {
  const t = normalize(text);

  // 感想の差し替え
  const km = t.match(/^感想\s*(?:No\.?\s*(\d+)\s*)?[:：]?\s*([\s\S]+)$/);
  if (km && km[2].trim()) {
    const row = await pickRow(km[1] ? parseInt(km[1]) : null);
    if (!row) return ["公開待ちの下書きがありません。「一覧」で確認できます。"];
    await sb.from("blog_queue").update({ impression_draft: km[2].trim(), updated_at: new Date().toISOString() }).eq("id", row.id);
    return [`No.${row.id} の感想をこの文章に差し替えました。\n内容がよければ「おまかせ公開」と返信してください。`];
  }

  const m = t.match(/^(おまかせ公開|お任せ公開|公開|見送り|一覧|ヘルプ|再送)\s*(?:No\.?\s*)?(\d+)?$/i);
  if (!m) return [HELP];
  const cmd = m[1] === "お任せ公開" ? "おまかせ公開" : m[1];
  const n = m[2] ? parseInt(m[2]) : null;
  if (cmd === "ヘルプ") return [HELP];
  if (cmd === "一覧") {
    const { data } = await sb.from("blog_queue").select("id,title").eq("status", "wp_draft").order("id", { ascending: false }).limit(10);
    if (!data || !data.length) return ["公開待ちの下書きはありません。"];
    return ["公開待ち：\n" + data.map((r: any) => `No.${r.id} ${r.title}`).join("\n")];
  }
  const row = await pickRow(n);
  if (!row) return [n ? `No.${n} は公開待ちにありません。「一覧」で確認できます。` : "公開待ちの下書きはありません。"];
  if (cmd === "再送") return draftMessages(row, `${WP}/wp-admin/post.php?post=${row.wp_post_id}&action=edit`);
  if (cmd === "見送り") {
    await sb.from("blog_queue").update({ status: "skipped", updated_at: new Date().toISOString() }).eq("id", row.id);
    return [`No.${row.id}「${row.title}」は見送りにしました（WordPressの下書きは残っています）。`];
  }

  const post = await wp(`/posts/${row.wp_post_id}?context=edit`);
  let raw: string = (post.content && post.content.raw) || "";
  const titleRaw: string = (post.title && post.title.raw) || "";
  if (post.status === "trash") return [`No.${row.id} はWordPressでゴミ箱に入っています。`];
  const editUrl = `${WP}/wp-admin/post.php?post=${row.wp_post_id}&action=edit`;

  if (cmd === "おまかせ公開") {
    const imp = (row.impression_draft || "").trim();
    if (/【要記入：筆者の感想/.test(raw)) {
      if (!imp) return [`No.${row.id} は感想の案がありません。「感想 」のあとに文章を書いて送ってから、もう一度「おまかせ公開」と返信してください。`];
      raw = raw.replace(/【要記入：筆者の感想[^】]*】/g, esc(imp).replace(/\r?\n/g, "<br>"));
    }
    if (/【要記入：A8リンク/.test(raw)) {
      const block = a8Block(row);
      raw = raw.replace(/<p>\s*【要記入：A8リンク[^】]*】\s*<\/p>/g, block).replace(/【要記入：A8リンク[^】]*】/g, block);
    }
  }

  if (/【要記入/.test(raw + titleRaw)) {
    return [`No.${row.id} にまだ【要記入】が残っています。WordPressで埋めて保存してから、もう一度「公開」と返信してください。\n${editUrl}`];
  }
  const body: any = { status: "publish" };
  if (cmd === "おまかせ公開") body.content = raw;
  const done = await wp(`/posts/${row.wp_post_id}`, { method: "POST", body: JSON.stringify(body) });
  await sb.from("blog_queue").update({ status: "published", wp_link: done.link, updated_at: new Date().toISOString() }).eq("id", row.id);
  return [`公開しました：No.${row.id}「${titleRaw}」\n${done.link}`];
}

async function verifyLine(body: string, sig: string | null): Promise<boolean> {
  if (!sig) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(await secret("line_channel_secret")), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  const b64 = btoa(String.fromCharCode(...new Uint8Array(mac)));
  return b64 === sig;
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return new Response("ok");
  const body = await req.text();

  const ik = req.headers.get("x-internal-key");
  if (ik) {
    if (ik !== (await secret("blog_internal_key"))) return new Response("forbidden", { status: 403 });
    const p = JSON.parse(body);
    if (p.action === "create_draft") await createDraft(Number(p.id));
    if (p.action === "get_post") {
      try {
        const { data: row } = await sb.from("blog_queue").select("*").eq("id", Number(p.id)).single();
        const post = await wp(`/posts/${row.wp_post_id}?context=edit`);
        return Response.json({ status: post.status, link: post.link, title: post.title?.raw, content: post.content?.raw });
      } catch (e) { return new Response(String(e), { status: 500 }); }
    }
    if (p.action === "add_a8") {
      try { return new Response(await addA8(Number(p.id), Number(p.link_id), String(p.intro || ""))); }
      catch (e) { return new Response(String(e), { status: 500 }); }
    }
    if (p.action === "resend") {
      try { return new Response(await resend(Number(p.id))); }
      catch (e) { return new Response(String(e), { status: 500 }); }
    }
    if (p.action === "muse_send") {
      try { return new Response(await museSend(String(p.week_start))); }
      catch (e) { return new Response(String(e), { status: 500 }); }
    }
    if (p.action === "muse_fetch") {
      // 組み込みタスクが動画を取りに行くための、30分だけ使えるURLを返す
      try {
        const { data: row } = await sb.from("muse_requests").select("video_path").eq("id", Number(p.id)).single();
        if (!row?.video_path) throw new Error("no video for id " + p.id);
        const { data, error } = await sb.storage.from("muse").createSignedUrl(row.video_path, 1800);
        if (error || !data) throw new Error(error?.message || "sign failed");
        return Response.json({ url: data.signedUrl });
      } catch (e) { return new Response(String(e), { status: 500 }); }
    }
    return new Response("ok");
  }

  if (!(await verifyLine(body, req.headers.get("x-line-signature")))) return new Response("bad signature", { status: 401 });
  const me = await secret("line_user_id");
  const events = JSON.parse(body).events || [];
  for (const ev of events) {
    if (ev.type !== "message" || !ev.replyToken) continue;
    const mtype = ev.message?.type;
    if (mtype !== "text" && mtype !== "video") continue;
    if (ev.source?.userId !== me) { await lineReply(ev.replyToken, "このアカウントは通知専用です。"); continue; }
    if (mtype === "video") {
      // 動画の取り出しは時間がかかるので、LINE にはすぐ「ok」を返し、裏で処理して push で知らせる
      const job = (async () => {
        let msg: string;
        try { msg = await museReceive(String(ev.message.id)); } catch (e) { msg = "受け取れませんでした。もう一度送ってください。（" + String(e).slice(0, 80) + "）"; }
        try { await linePush(msg); } catch (_) { /* 送れなくても何もしない */ }
      })();
      // deno-lint-ignore no-explicit-any
      const rt = (globalThis as any).EdgeRuntime;
      if (rt?.waitUntil) rt.waitUntil(job); else await job;
      continue;
    }
    let ans: string[];
    try {
      const no = parseNo(ev.message.text);
      ans = no !== null ? [await museReserve(no)] : await handleText(ev.message.text);
    } catch (e) { ans = ["エラー：" + String(e).slice(0, 300)]; }
    await lineReply(ev.replyToken, ...ans);
  }
  return new Response("ok");
});
