// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "shop",
    platforms: [.macOS(.v13)],
    dependencies: [.package(url: "https://github.com/vapor/vapor.git", from: "4.89.0")],
    targets: [
        .target(name: "Shop"),
        .executableTarget(
            name: "App",
            dependencies: ["Shop", .product(name: "Vapor", package: "vapor")]
        ),
    ]
)
