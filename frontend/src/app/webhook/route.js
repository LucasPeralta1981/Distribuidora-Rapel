export async function POST(request) {

  const cuerpo =
    await request.text();

  // Etapa 4: se reenvían la consulta (data.id, type) y los encabezados de
  // firma de Mercado Pago; sin ellos el backend rechaza la notificación.
  const consulta =
    new URL(request.url).search;

  const encabezados = {
    "Content-Type":
      request.headers.get(
        "content-type"
      ) || "application/json"
  };

  for (const nombre of ["x-signature", "x-request-id"]) {
    const valor = request.headers.get(nombre);
    if (valor) encabezados[nombre] = valor;
  }

  const respuesta =
    await fetch(
      `${process.env.BACKEND_INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"}/webhook/${consulta}`,
      {
        method: "POST",

        headers: encabezados,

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
