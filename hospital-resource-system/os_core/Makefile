CXX = g++
CXXFLAGS = -std=c++17 -O2 -Wall -pthread
SRC = main.cpp banker.cpp deadlock_detection.cpp resource_manager.cpp
BIN = hospital_os_engine

$(BIN): $(SRC) banker.h deadlock_detection.h resource_manager.h json_lite.hpp
	$(CXX) $(CXXFLAGS) $(SRC) -o $(BIN)

clean:
	rm -f $(BIN)

.PHONY: clean
