#!/bin/bash

for i in {1..10}
do
    python load_games.py >> log.txt
done
