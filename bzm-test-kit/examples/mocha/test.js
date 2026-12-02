const assert = require('assert');

describe('blazedemo', function () {
  this.timeout(30000);

  it('home page loads', async function () {
    const res = await fetch('https://blazedemo.com/');
    assert.strictEqual(res.status, 200);
  });
});
