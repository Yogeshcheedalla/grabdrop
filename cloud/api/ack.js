import { cors, getDb } from "./_shared.js";

export default async function handler(req, res) {
  cors(res);
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });

  try {
    const transferId = Number(req.body?.transferId);
    if (!transferId) return res.status(400).json({ error: "transferId is required" });

    const sql = getDb();
    await sql`
      UPDATE transfers
      SET status = 'downloaded'
      WHERE id = ${transferId}
    `;
    return res.status(200).json({ ok: true });
  } catch (err) {
    return res.status(500).json({ error: err.message || "internal error" });
  }
}
