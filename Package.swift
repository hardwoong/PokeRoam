// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "PokeRoam",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "PokeRoam", targets: ["PokeRoam"])
    ],
    targets: [
        .executableTarget(
            name: "PokeRoam",
            path: "Sources/PokeRoam",
            resources: [
                .copy("Resources/pokemon_catalog.json"),
                .copy("Resources/gimmighoul_coin.png"),
                .copy("Resources/version.json")
            ],
            linkerSettings: [
                .linkedLibrary("sqlite3"),
                .linkedFramework("Carbon")
            ]
        )
    ]
)
