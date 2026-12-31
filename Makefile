.DEFAULT_GOAL := demo
.PHONY: demo test run-server run-render clean
demo:
	mkdir -p media icestorm-db
	test -f users.json || cp users.example.json users.json
	test -f media/demo-1.mp3 || ffmpeg -hide_banner -loglevel error -f lavfi -i anullsrc=r=44100:cl=stereo -t 10 -c:a libmp3lame media/demo-1.mp3
	test -f media/demo-2.mp3 || ffmpeg -hide_banner -loglevel error -f lavfi -i anullsrc=r=44100:cl=stereo -t 15 -c:a libmp3lame media/demo-2.mp3
test:
	python3 -m pytest -v test
run-server:
	python3 media_server.py server.config
run-render:
	python3 media_render.py render.config
clean:
	$(RM) -r .pytest_cache __pycache__ test/__pycache__
