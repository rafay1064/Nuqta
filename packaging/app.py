"""The first file the packaged app runs."""

import multiprocessing

from nuqta.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # without this, a worker process on Windows would open the app again
    main()
