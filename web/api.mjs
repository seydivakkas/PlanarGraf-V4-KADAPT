export async function call(body, transport = fetch) {
  let res = await transport("/api/solve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let r = await res.json();
  if (!res.ok) throw Error(r.error || "Çözüm hatası");
  return r;
}
