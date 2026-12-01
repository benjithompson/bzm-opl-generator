import static org.junit.Assert.assertEquals;

import java.net.HttpURLConnection;
import java.net.URL;
import org.junit.Test;

public class BlazedemoTest {
    @Test
    public void homePageLoads() throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL("https://blazedemo.com/").openConnection();
        assertEquals(200, c.getResponseCode());
    }
}
