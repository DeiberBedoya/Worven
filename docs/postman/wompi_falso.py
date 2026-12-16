"""Wompi falso para probar los pagos en local sin llaves reales ni internet.

El backend no confía en el aviso del webhook: toma el id de la transacción y la
consulta a Wompi. Este servidor hace de Wompi para que esa consulta funcione con
las transacciones que inventa la colección de Postman.

    python docs/postman/wompi_falso.py

Solo escucha en este computador y guarda todo en memoria. Nunca usarlo en producción.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST, PUERTO = '127.0.0.1', 9000
RUTA = '/v1/transactions'
transacciones = {}


class WompiFalso(BaseHTTPRequestHandler):
    def _responder(self, codigo, cuerpo):
        datos = json.dumps(cuerpo).encode('utf-8')
        self.send_response(codigo)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_POST(self):
        """Registra una transacción (esto no existe en el Wompi real)."""
        largo = int(self.headers.get('Content-Length') or 0)
        cuerpo = self.rfile.read(largo)
        if self.path.rstrip('/') != RUTA:
            return self._responder(404, {'error': 'Ruta desconocida'})
        try:
            transaccion = json.loads(cuerpo)
            transacciones[str(transaccion['id'])] = transaccion
        except (ValueError, KeyError, TypeError):
            return self._responder(400, {'error': 'Se espera un JSON con el campo id'})
        self._responder(201, {'data': transaccion})

    def do_GET(self):
        """Consulta una transacción, con el mismo formato que responde Wompi."""
        ruta, _, id_transaccion = self.path.rpartition('/')
        if ruta != RUTA or id_transaccion not in transacciones:
            return self._responder(404, {'error': {'type': 'NOT_FOUND_ERROR'}})
        self._responder(200, {'data': transacciones[id_transaccion]})


if __name__ == '__main__':
    print(f'Wompi falso en http://{HOST}:{PUERTO}/v1 (Ctrl+C para cerrar)')
    try:
        HTTPServer((HOST, PUERTO), WompiFalso).serve_forever()
    except KeyboardInterrupt:
        pass
