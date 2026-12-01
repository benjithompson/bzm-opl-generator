import static org.testng.Assert.assertEquals;

import java.net.HttpURLConnection;
import java.net.URL;
import org.testng.annotations.Test;

public class BlazedemoTest {
    @Test
    public void homePageLoads() throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL("https://blazedemo.com/").openConnection();
        assertEquals(c.getResponseCode(), 200);
    }
}
