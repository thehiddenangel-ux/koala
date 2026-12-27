import logging
from kowala.app import Kowala

logging.basicConfig(filename="kowala.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
Kowala().mainloop()
