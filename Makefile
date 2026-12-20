PY ?= python3
PORT ?= 8000

.PHONY: setup data train backtest serve test clean deploy

setup:            ## install the two libraries the training scripts need
	$(PY) -m pip install --quiet numpy

data:             ## download METAR history and rebuild the sample table
	$(PY) scripts/fetch_metar.py
	$(PY) scripts/build_dataset.py

train: data       ## train the observation model and the outlook model
	$(PY) scripts/train.py
	$(PY) scripts/train_outlook.py

backtest: train   ## rebuild reports/ and the human-readable backtest page
	$(PY) scripts/derive_window.py
	$(PY) scripts/render_backtest.py

serve:            ## local API + site on http://127.0.0.1:$(PORT)
	$(PY) scripts/serve.py --port $(PORT)

test:             ## unit tests
	$(PY) -m unittest discover -s tests -v

clean:
	rm -rf data/live reports/__pycache__ .aws-sam

deploy:           ## one command: package and deploy the whole stack
	./infra/deploy.sh
