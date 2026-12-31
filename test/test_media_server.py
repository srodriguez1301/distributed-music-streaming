import Ice

from media_server import Spotifice, main

from .icetest import IceTestCase


class TestServer(IceTestCase):
    server_port = 10000

    def setUp(self):
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'test/media'
        }
        server_endpoint = f'mediaServer1:default -p {self.server_port} -t 500'
        self.create_server(main, server_props)
        self.sut = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)


class MusicLibraryTests(TestServer):
    def test_get_all_tracks(self):
        tracks = self.sut.get_all_tracks()
        self.assertEqual(len(tracks), 4) 
        self.assertEqual(tracks[0].id, '1s.mp3')

    def test_get_track_info(self):
        track = self.sut.get_track_info('1s.mp3')
        self.assertEqual(track.id, '1s.mp3')
        self.assertEqual(track.title, '1s')

    def test_get_track_info_wrong_track(self):
        with self.assertRaises(Spotifice.TrackError) as cm:
            self.sut.get_track_info('bad-track-id')

        self.assertEqual(cm.exception.item, 'bad-track-id')
        self.assertEqual(cm.exception.reason, 'Track not found')


class StreamManagerTests(TestServer):
    def test_open_stream_wrong_track(self):
        track_id = 'bad-track-id'
        render_id = self.client_ic.stringToIdentity('bad-render-id')

        with self.assertRaises(Spotifice.TrackError) as cm:
            self.sut.open_stream(track_id, render_id)

        self.assertEqual(cm.exception.item, 'bad-track-id')
        self.assertEqual(cm.exception.reason, 'Track not found')

    def test_open_stream_wrong_render(self):
        tracks = self.sut.get_all_tracks()
        track_id = tracks[0].id
        render_id = Ice.Identity(name='')

        with self.assertRaises(Spotifice.BadIdentity) as cm:
            self.sut.open_stream(track_id, render_id)

        self.assertEqual(cm.exception.item, '')
        self.assertEqual(cm.exception.reason, 'Invalid render identity')

    def test_get_audio_chunk(self):
        track_id = self.sut.get_all_tracks()[0].id
        render_id = Ice.Identity(name='fake-render-id')

        self.sut.open_stream(track_id, render_id)
        chunk = self.sut.get_audio_chunk(render_id, 1024)

        self.assertGreater(len(chunk), 0)

        # check same bytes as actual file
        with open('test/media/1s.mp3', 'rb') as f:
            expected = f.read(len(chunk))
            self.assertEqual(chunk, expected)

    def test_get_audio_chunk_not_open_stream(self):
        render_id = Ice.Identity(name='missing-render-id')

        with self.assertRaises(Spotifice.StreamError) as cm:
            self.sut.get_audio_chunk(render_id, 1024)

        self.assertEqual(cm.exception.item, 'missing-render-id')
        self.assertEqual(cm.exception.reason, 'No open stream for render')

  
    
    # test para comprobar que el servidor devuelve todas las playlists con toda la informacion. Primero llamamos al metodo
    # 'get_all_playlist()' que devuelve una lista de objetos Spotifice.Playlist, comprobamos que nos llegue una lista, y recorremos
    # todas las playlists comprobando que todos los elementos sean del tipo Spotifice.Playlist y que si por ejemplo, es string o int  
    # en el .playlist devuelva ese tipo. Para finalizar se muestra toda la informacion.   
    def test_get_all_playlists(self):
        playlists = self.sut.get_all_playlists()
        self.assertIsInstance(playlists, list)

        print(f"\nTotal playlists: {len(playlists)}")
        for pl in playlists:
            self.assertIsInstance(pl, Spotifice.Playlist)
            self.assertIsInstance(pl.id, str)
            self.assertIsInstance(pl.name, str)
            self.assertIsInstance(pl.owner, str)
            self.assertIsInstance(pl.created_at, int)
            self.assertGreaterEqual(pl.created_at, 0)
            self.assertIsInstance(pl.track_ids, list)

            print(f"\nID: {pl.id}")
            print(f"   Nombre: {pl.name}")
            print(f"   Descripción: {pl.description}")
            print(f"   Owner: {pl.owner}")

            from datetime import datetime
            fecha = datetime.fromtimestamp(pl.created_at)
            print(f"   created_at: {fecha.strftime('%d-%m-%Y')}")
            print(f"   Nº de pistas: {len(pl.track_ids)}")
            print(f"   Primeras pistas: {pl.track_ids[:3]}") 


    # Este test comprueba que get_playlist() devuelve correctamente una playlist. Primero llamamos al metodo 
    # 'get_all_playlists' para leer todas las playlist, luego llamamos a 'get_playlist(playlist_id)' y el servidor busca la
    # playlist correpondiente a ese id, luego comprobamos que tenemos los mismos tipos de datos (que si es un int siga siendo un
    # int), y por ultimo, imprimimos por pantalla el resultado.
    def test_get_playlist_by_id(self):
        playlists = self.sut.get_all_playlists()
        if not playlists:
            self.skipTest("No hay playlists")

        first_id = playlists[0].id
        pl = self.sut.get_playlist(first_id)

        self.assertEqual(pl.id, first_id)
        self.assertIsInstance(pl.created_at, int)
        self.assertGreater(pl.created_at, 0)
        self.assertIsInstance(pl.track_ids, list)

        print(f"\nPlaylist obtenida:")
        print(f"   ID: {pl.id}")
        print(f"   Nombre: {pl.name}")
        print(f"   Owner: {pl.owner}")
        print(f"   Descripción: {pl.description or '(sin descripción)'}")

        from datetime import datetime
        try:
            fecha = datetime.fromtimestamp(pl.created_at)
            print(f"   created_at: {fecha.strftime('%d-%m-%Y')}")
        except Exception:
            print("   No se puedo convertir la fecha")
        print(f"   Nº de pistas: {len(pl.track_ids)}")