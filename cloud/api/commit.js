import { cors, getDb } from "./_shared.js";

export default async function handler(req, res) {
  cors(res);
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });

  try {
    const transferId = Number(req.body?.transferId);
    if (!transferId) return res.status(400).json({ error: "transferId is required" });

    const sql = getDb();
    const rows = await sql`
      UPDATE transfers
      SET status = 'ready'
      WHERE id = ${transferId} AND status = 'uploading'
      RETURNING id, room_code, filename, size_bytes
    `;
    if (!rows.length) return res.status(404).json({ error: "transfer not found" });
    return res.status(200).json({ ok: true, transfer: rows[0] });
  } catch (err) {
    return res.status(500).json({ error: err.message || "internal error" });
  }
}
