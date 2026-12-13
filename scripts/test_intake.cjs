// Run with node scripts/test_intake.cjs. No browser or dependencies required.
const assert = require('node:assert/strict');
const html = require('node:fs').readFileSync(__dirname + '/../assets/intake.html', 'utf8');
const source = html.split('<script>')[1].split('</script>')[0];
new Function(source); // Syntax check the complete embedded script.
const shape = new Function(source.slice(0, source.indexOf('const fields=')) + 'return shape')();
const polygon = (corners, grid=1) => shape(corners.join('\n'), grid);

const notch = [[0,0],[48,0],[48,24],[32,24],[32,40],[0,40]];
assert.deepEqual(polygon(notch).keep, [[32,24,16,16]]);
assert.equal(polygon([...notch.reverse(), notch[0]]).usable, 1664);
assert.equal(polygon([[0,0],[4,0],[0,4]]).usable, 6);
assert.equal(polygon([[0,0],[4,0],[0,4]], .5).usable, 7);
assert.equal(polygon([[0,0],[6,0],[6,6],[4,6],[4,2],[2,2],[2,6],[0,6]]).usable, 28);
assert.throws(() => polygon([[0,0],[4,4],[4,0],[0,4]]), /crosses/);
assert.throws(() => polygon([[0,0],[4,0],[2,0],[2,2]]), /doubles back/);
assert.throws(() => polygon([[0,0],[4.5,0],[0,4]]), /grid/);
assert.throws(() => polygon([[0,0],[401,0],[0,400]]), /100,000/);

const {dimensions,checkDimensions} = new Function(source.slice(0,source.indexOf('const fields=')) +
  'return {dimensions,checkDimensions}')();
assert.deepEqual(dimensions,require('../references/room-dimensions.json'));
for(const [name,[a,b,c,d]] of Object.entries(dimensions)){
  checkDimensions(name,a,c);
  checkDimensions(name.toLowerCase(),d,b);
  for(const [x,y] of [[a-1,c],[b+1,d],[a,c-1],[b,d+1]]){
    assert.throws(()=>checkDimensions(name,x,y), /requires/);
  }
}
