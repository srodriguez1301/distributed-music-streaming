from gst_player import GstPlayer
from media_render import Spotifice
from media_render import main as render_main
from media_server import main as server_main

from .icetest import IceTestCase
import datetime
import time
import json
from pathlib import Path


class TestRender(IceTestCase):
    render_port = 10001
    server_port = 10000

    def setUp(self):
        server_props = {
            'MediaServerAdapter.Endpoints': f'tcp -p {self.server_port}',
            'MediaServer.Content': 'media'}
        server_endpoint = f'mediaServer1:default -p {self.server_port} -t 500'
        self.create_server(server_main, server_props)

        player = GstPlayer()
        player.start()
        self.addCleanup(player.shutdown)

        render_props = {
            'MediaRenderAdapter.Endpoints': f'tcp -p {self.render_port}'}
        render_enpoint = f'mediaRender1:default -p {self.render_port} -t 500'
        self.create_server(render_main, render_props, player)

        self.server = self.create_proxy(server_endpoint, Spotifice.MediaServerPrx)
        self.sut = self.create_proxy(render_enpoint, Spotifice.MediaRenderPrx)


class PlaybackTests(TestRender):
    def test_id(self):
        self.assertEqual(self.sut.ice_id(), '::Spotifice::MediaRender')

    def test_stop_is_idempotent(self):
        self.sut.stop()
        self.sut.stop()

    def test_play_unbound_server(self):
        with self.assertRaises(Spotifice.BadReference) as cm:
            self.sut.play()

        self.assertEqual(cm.exception.reason, "No MediaServer bound")

    def test_play_unloaded_track(self):
        self.sut.bind_media_server(self.server)

        with self.assertRaises(Spotifice.TrackError) as cm:
            self.sut.play()

        self.assertEqual(cm.exception.reason, "No track loaded")

    def test_normal_play(self):
        tracks = self.server.get_all_tracks()
        self.sut.bind_media_server(self.server)
        self.sut.load_track(tracks[1].id)

        self.sut.play()

    def test_can_not_play_if_player_busy(self):
        tracks = self.server.get_all_tracks()
        self.sut.bind_media_server(self.server)
        self.sut.load_track(tracks[1].id)

        self.sut.play()

        with self.assertRaises(Spotifice.PlayerError) as cm:
            self.sut.play()

        self.assertEqual(cm.exception.reason, "Already playing")


    # comprueba eu se carga correctamente una playlist del servidor. Primero creamos un proxy al servidor y al render, enlazamos
    # el render con el servidor y obtenemos todas las playlist del seervidor,cogemos la primera y le pedimos al render el estado
    # actual, para finalizar imprimimos por pantalla 

    def test_load_playlist(self):
        server = self.create_proxy('mediaServer1:default -p 10000 -t 500', Spotifice.MediaServerPrx)
        render = self.create_proxy('mediaRender1:default -p 10001 -t 500', Spotifice.MediaRenderPrx)

        render.bind_media_server(server)

        playlists = server.get_all_playlists()
        assert playlists, "No hay playlists disponibles en el servidor"

        first_pl = playlists[0]
        print(f"\nCargando playlist '{first_pl.id}'...")

        render.load_playlist(first_pl.id)

        status = render.get_status()

        assert status.current_track_id != "", "No se cargó ninguna pista"
        assert status.repeat is False, "El modo repeat debe estar desactivado por defecto"

        from datetime import datetime
        print(f"\n Playlist cargada correctamente:")
        print(f"   ID: {first_pl.id}")
        print(f"   Nombre: {first_pl.name}")
        print(f"   Owner: {first_pl.owner}")
        print(f"   Nº de canciones: {len(first_pl.track_ids)}")
        fecha = datetime.fromtimestamp(first_pl.created_at)
        print(f"   Fecha: {fecha.strftime('%d-%m-%Y')}")
        print(f"   Pista actual: {status.current_track_id}")
 


    