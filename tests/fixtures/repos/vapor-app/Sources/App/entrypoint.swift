import Vapor

@main
enum Entrypoint {
    static func main() async throws {
        let app = Application(.development)
        defer { app.shutdown() }
        try routes(app)
        try app.run()
    }
}
