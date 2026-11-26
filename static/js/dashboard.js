
(function () {
  // Mobile dashboard menu
  var toggle = document.getElementById('menu-toggle');
  var sidebar = document.querySelector('.sidebar');

  if (toggle && sidebar) {
    toggle.addEventListener('click', function () {
      sidebar.classList.toggle('open');
    });
  }

  // Staff session warning
  var modal = document.getElementById('session-warning');

  if (!modal) return;

  var left = document.getElementById('session-left');
  var stayButton = document.getElementById('stay-btn');

  function csrf() {
    var match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : '';
  }

  function poll() {
    fetch('/dashboard/session/status/', {
      headers: {
        'X-Requested-With': 'XMLHttpRequest'
      },
      credentials: 'same-origin'
    })
      .then(function (response) {
        if (response.status === 401) {
          window.location.href = '/staff/login/';
          return null;
        }

        if (!response.ok) {
          throw new Error('Session check failed');
        }

        return response.json();
      })
      .then(function (data) {
        if (!data) return;

        if (data.seconds_left <= data.warn_at) {
          modal.classList.remove('d-none');

          var minutes = Math.floor(data.seconds_left / 60);
          var seconds = data.seconds_left % 60;

          if (left) {
            left.textContent =
              minutes + ':' + (seconds < 10 ? '0' : '') + seconds;
          }

          if (stayButton) {
            stayButton.style.display =
              data.limited_by_absolute ? 'none' : 'inline-block';
          }
        } else {
          modal.classList.add('d-none');
        }
      })
      .catch(function (error) {
        console.warn('Session status check failed:', error);
      });
  }

  // Check immediately, then every 30 seconds
  poll();
  setInterval(poll, 30000);

  // Extend idle session without extending absolute session expiry
  if (stayButton) {
    stayButton.addEventListener('click', function () {
      stayButton.disabled = true;

      fetch('/dashboard/session/keepalive/', {
        method: 'POST',
        headers: {
          'X-CSRFToken': csrf(),
          'X-Requested-With': 'XMLHttpRequest'
        },
        credentials: 'same-origin'
      })
        .then(function (response) {
          if (response.status === 401) {
            window.location.href = '/staff/login/';
            return null;
          }

          if (!response.ok) {
            throw new Error('Could not extend idle session');
          }

          return response.json();
        })
        .then(function (data) {
          if (data && data.ok) {
            return poll();
          }
        })
        .catch(function (error) {
          console.error('Session keepalive failed:', error);
        })
        .finally(function () {
          stayButton.disabled = false;
        });
    });
  }
})();
