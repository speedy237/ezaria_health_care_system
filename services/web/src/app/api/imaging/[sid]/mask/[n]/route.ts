import { apiBinary } from "@/lib/api";

const ID = /^[0-9a-f]{8}(-[0-9a-f]{8}){4}$/;

export async function GET(_: Request, { params }: { params: Promise<{ sid: string; n: string }> }) {
  const { sid, n } = await params;
  if (!ID.test(sid) || !/^[12]$/.test(n)) return new Response(null, { status: 404 });
  return apiBinary(`/api/v1/imaging/studies/${sid}/mask/${n}.png`);
}
