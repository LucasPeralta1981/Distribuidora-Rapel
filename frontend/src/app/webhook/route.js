export async function POST(request) {

  const cuerpo =
    await request.text();

  const respuesta =
    await fetch(
      `${process.env.BACKEND_INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/webhook/`,
      {
        method: "POST",

        headers: {
          "Content-Type":
            request.headers.get(
              "content-type"
            ) || "application/json"
        },

        body: cuerpo
      }
    );

  return new Response(
    await respuesta.text(),
    {
      status: respuesta.status,

      headers: {
        "Content-Type":
          respuesta.headers.get(
            "content-type"
          ) || "application/json"
      }
    }
  );
}
