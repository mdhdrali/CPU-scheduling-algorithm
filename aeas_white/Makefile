CC     = gcc
CFLAGS = -Wall -Wextra -O2
LIBS   = -lm
TARGET = aeas

all: $(TARGET)

$(TARGET): aeas.c
	$(CC) $(CFLAGS) -o $(TARGET) aeas.c $(LIBS)
	@echo "Build successful. Run: ./aeas"

clean:
	rm -f $(TARGET)

run: $(TARGET)
	./$(TARGET)

.PHONY: all clean run
