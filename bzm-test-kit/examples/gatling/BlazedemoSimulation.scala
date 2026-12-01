import io.gatling.core.Predef._
import io.gatling.http.Predef._
import scala.concurrent.duration._

class BlazedemoSimulation extends Simulation {
  // Taurus passes the YAML load as system properties (seconds for times).
  val users = Integer.getInteger("concurrency", 1).toInt
  val rampUp = Integer.getInteger("ramp-up", 0).toInt
  val holdFor = Integer.getInteger("hold-for", 60).toInt

  val visit = scenario("blazedemo")
    .during((rampUp + holdFor).seconds) {
      exec(http("home").get("/").check(substring("Welcome to the Simple Travel Agency!")))
        .pause(1)
        .exec(http("find flights").post("/reserve.php")
          .formParam("fromPort", "Paris").formParam("toPort", "London")
          .check(substring("Flights from Paris to London")))
        .pause(1)
    }

  setUp(visit.inject(rampUsers(users).during(rampUp.seconds)))
    .protocols(http.baseUrl("https://blazedemo.com"))
}
