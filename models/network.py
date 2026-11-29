import numpy as np


class Network:

    def __init__(self, locations, roads):

        self.locations = locations
        self.n = len(locations)

        self.location_to_index = {
            location: i
            for i, location in enumerate(locations)
        }

        self.distances = np.full(
            (self.n, self.n),
            np.inf
        )

        np.fill_diagonal(self.distances, 0)

        for start, end, distance in roads:

            i = self.location_to_index[start]
            j = self.location_to_index[end]

            self.distances[i, j] = distance
            self.distances[j, i] = distance

        self._floyd_warshall()

    def _floyd_warshall(self):

        for k in range(self.n):
            for i in range(self.n):
                for j in range(self.n):

                    new_distance = (
                        self.distances[i, k]
                        + self.distances[k, j]
                    )

                    if new_distance < self.distances[i, j]:
                        self.distances[i, j] = new_distance

    def get_distance(self, start, end):

        i = self.location_to_index[start]
        j = self.location_to_index[end]

        return self.distances[i, j]

    def display_matrix(self):

        print("\nShortest Distance Matrix:\n")

        print("     ", end="")

        for location in self.locations:
            print(f"{location:>6}", end="")

        print()

        for i, location in enumerate(self.locations):

            print(f"{location:>5}", end="")

            for j in range(self.n):
                print(f"{self.distances[i, j]:6.1f}", end="")

            print()
